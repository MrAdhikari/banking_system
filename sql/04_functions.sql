-- =============================================================================
-- 04_functions.sql
-- PL/pgSQL functions enforcing cross-row financial invariants, audit logging,
-- and ledger reconciliation.
--
-- Note: Safe to re-run (CREATE OR REPLACE FUNCTION).
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. Enforce append-only ledger (account_entries cannot be updated or deleted)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION prevent_ledger_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'account_entries is append-only; % operations are prohibited (record a reversal transaction instead)', TG_OP
        USING ERRCODE = 'integrity_constraint_violation';
END;
$$;

-- -----------------------------------------------------------------------------
-- 2. Reject ledger postings to non-active accounts (frozen or closed)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION validate_account_entry_posting()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_status VARCHAR(20);
BEGIN
    SELECT status
    INTO v_status
    FROM accounts
    WHERE account_id = NEW.account_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Account % does not exist', NEW.account_id
            USING ERRCODE = 'foreign_key_violation';
    END IF;

    IF v_status <> 'active' THEN
        RAISE EXCEPTION 'Cannot post ledger entry to account % with status %', NEW.account_id, v_status
            USING ERRCODE = 'check_violation';
    END IF;

    RETURN NEW;
END;
$$;

-- -----------------------------------------------------------------------------
-- 3. Enforce account_types.minimum_balance on balance decreases for open accounts
--    (closed accounts are governed by chk_accounts_closed_zero_balance: balance = 0)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION validate_account_minimum_balance()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_min_balance NUMERIC(18,2);
BEGIN
    IF NEW.status <> 'closed' AND NEW.balance < OLD.balance THEN
        SELECT minimum_balance
        INTO v_min_balance
        FROM account_types
        WHERE account_type_id = NEW.account_type_id;

        IF NEW.balance < v_min_balance THEN
            RAISE EXCEPTION 'Account % balance (%) cannot fall below minimum balance (%)',
                NEW.account_id, NEW.balance, v_min_balance
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;

    RETURN NEW;
END;
$$;

-- -----------------------------------------------------------------------------
-- 4. Verify ledger consistency for completed transactions at commit time
--    - transfer:   double-entry balanced (debit_total = credit_total = amount, >= 2 entries)
--    - deposit:    credit_total = amount (optional matching debit settlement entry)
--    - withdrawal: debit_total = amount (optional matching credit settlement entry)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION validate_transaction_ledger_balance()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_tx_id BIGINT;
    v_tx_type VARCHAR(20);
    v_tx_amount NUMERIC(18,2);
    v_tx_status VARCHAR(20);
    v_debit_total NUMERIC(18,2);
    v_credit_total NUMERIC(18,2);
    v_entry_count BIGINT;
BEGIN
    v_tx_id := NEW.transaction_id;

    SELECT transaction_type, amount, status
    INTO v_tx_type, v_tx_amount, v_tx_status
    FROM transactions
    WHERE transaction_id = v_tx_id;

    IF NOT FOUND OR v_tx_status <> 'completed' THEN
        RETURN NULL;
    END IF;

    SELECT
        COALESCE(SUM(CASE WHEN entry_type = 'debit' THEN amount ELSE 0 END), 0),
        COALESCE(SUM(CASE WHEN entry_type = 'credit' THEN amount ELSE 0 END), 0),
        COUNT(*)
    INTO v_debit_total, v_credit_total, v_entry_count
    FROM account_entries
    WHERE transaction_id = v_tx_id;

    IF v_tx_type = 'transfer' THEN
        IF v_entry_count < 2 OR v_debit_total <> v_credit_total OR v_debit_total <> v_tx_amount THEN
            RAISE EXCEPTION
                'Unbalanced transfer ledger for transaction %: expected amount=%, got debits=%, credits=%, entries=%',
                v_tx_id, v_tx_amount, v_debit_total, v_credit_total, v_entry_count
                USING ERRCODE = 'check_violation';
        END IF;
    ELSIF v_tx_type = 'deposit' THEN
        IF v_credit_total <> v_tx_amount OR (v_debit_total <> 0 AND v_debit_total <> v_tx_amount) THEN
            RAISE EXCEPTION
                'Invalid deposit ledger for transaction %: expected credit=%, got debits=%, credits=%',
                v_tx_id, v_tx_amount, v_debit_total, v_credit_total
                USING ERRCODE = 'check_violation';
        END IF;
    ELSIF v_tx_type = 'withdrawal' THEN
        IF v_debit_total <> v_tx_amount OR (v_credit_total <> 0 AND v_credit_total <> v_tx_amount) THEN
            RAISE EXCEPTION
                'Invalid withdrawal ledger for transaction %: expected debit=%, got debits=%, credits=%',
                v_tx_id, v_tx_amount, v_debit_total, v_credit_total
                USING ERRCODE = 'check_violation';
        END IF;
    END IF;

    RETURN NULL;
END;
$$;

-- -----------------------------------------------------------------------------
-- 5. Generic audit logging trigger function
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION log_audit_event()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_entity_id BIGINT;
    v_details JSONB;
BEGIN
    IF TG_TABLE_NAME = 'customers' THEN
        v_entity_id := NEW.customer_id;
        v_details := jsonb_build_object(
            'full_name', NEW.full_name,
            'email', NEW.email
        );
    ELSIF TG_TABLE_NAME = 'accounts' THEN
        v_entity_id := NEW.account_id;
        IF TG_OP = 'INSERT' THEN
            v_details := jsonb_build_object(
                'account_number', NEW.account_number,
                'customer_id', NEW.customer_id,
                'branch_id', NEW.branch_id,
                'account_type_id', NEW.account_type_id,
                'status', NEW.status,
                'balance', NEW.balance
            );
        ELSE
            v_details := jsonb_build_object(
                'account_number', NEW.account_number,
                'old_status', OLD.status,
                'new_status', NEW.status,
                'old_branch_id', OLD.branch_id,
                'new_branch_id', NEW.branch_id,
                'old_account_type_id', OLD.account_type_id,
                'new_account_type_id', NEW.account_type_id,
                'balance', NEW.balance
            );
        END IF;
    ELSIF TG_TABLE_NAME = 'transactions' THEN
        v_entity_id := NEW.transaction_id;
        IF TG_OP = 'INSERT' THEN
            v_details := jsonb_build_object(
                'reference_id', NEW.reference_id,
                'transaction_type', NEW.transaction_type,
                'amount', NEW.amount,
                'status', NEW.status
            );
        ELSE
            v_details := jsonb_build_object(
                'reference_id', NEW.reference_id,
                'transaction_type', NEW.transaction_type,
                'amount', NEW.amount,
                'old_status', OLD.status,
                'new_status', NEW.status
            );
        END IF;
    ELSE
        v_entity_id := NULL;
        v_details := to_jsonb(NEW);
    END IF;

    INSERT INTO audit_logs (entity_name, entity_id, action, details)
    VALUES (TG_TABLE_NAME, v_entity_id, lower(TG_OP), v_details);

    RETURN NEW;
END;
$$;

-- -----------------------------------------------------------------------------
-- 6. Convenience balance & reconciliation functions
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION get_account_balance(p_account_id BIGINT)
RETURNS NUMERIC(18,2)
LANGUAGE sql
STABLE
AS $$
    SELECT balance
    FROM accounts
    WHERE account_id = p_account_id;
$$;

CREATE OR REPLACE FUNCTION reconcile_account_balance(p_account_id BIGINT)
RETURNS TABLE (
    account_id BIGINT,
    stored_balance NUMERIC(18,2),
    ledger_balance NUMERIC(18,2),
    discrepancy NUMERIC(18,2),
    is_reconciled BOOLEAN
)
LANGUAGE sql
STABLE
AS $$
    WITH ledger AS (
        SELECT
            ae.account_id,
            COALESCE(
                SUM(
                    CASE
                        WHEN ae.entry_type = 'credit' THEN ae.amount
                        ELSE -ae.amount
                    END
                ),
                0
            )::NUMERIC(18,2) AS computed_balance
        FROM account_entries ae
        INNER JOIN transactions t
            ON t.transaction_id = ae.transaction_id
        WHERE ae.account_id = p_account_id
          AND t.status IN ('completed', 'reversed')
        GROUP BY ae.account_id
    )
    SELECT
        a.account_id,
        a.balance AS stored_balance,
        COALESCE(l.computed_balance, 0.00)::NUMERIC(18,2) AS ledger_balance,
        (a.balance - COALESCE(l.computed_balance, 0.00))::NUMERIC(18,2) AS discrepancy,
        (a.balance = COALESCE(l.computed_balance, 0.00)) AS is_reconciled
    FROM accounts a
    LEFT JOIN ledger l
        ON l.account_id = a.account_id
    WHERE a.account_id = p_account_id;
$$;
