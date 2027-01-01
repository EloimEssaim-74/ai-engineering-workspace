BEGIN;
LOCK TABLE expenses, expense_audit IN ACCESS EXCLUSIVE MODE;
DO $$
BEGIN
    IF current_database() NOT IN ('p04_test','p04_dev')
       OR EXISTS (SELECT FROM expenses) OR EXISTS (SELECT FROM expense_audit)
    THEN RAISE EXCEPTION 'requires empty P04 database';
    END IF;
END $$;
DROP TABLE expense_audit;
DROP TABLE expenses;
COMMIT;
