BEGIN;
INSERT INTO expenses(id,idempotency_key,payload_sha256,amount_cents,spent_on,note)
VALUES ('00000000-0000-0000-0000-000000000001','Case',repeat('a',64),1250,
        (now() AT TIME ZONE 'Asia/Shanghai')::date,'午饭v'),
       ('00000000-0000-0000-0000-000000000002','case',repeat('b',64),100000000,'2020-01-01',NULL);
INSERT INTO expense_audit(expense_id,event_type,amount_cents,spent_on,note,idempotency_key,payload_sha256)
SELECT id,'expense_created',amount_cents,spent_on,note,idempotency_key,payload_sha256 FROM expenses;
DO $$
BEGIN
 IF (SELECT count(*) FROM expenses e JOIN expense_audit a ON e.id=a.expense_id
     WHERE (e.amount_cents,e.spent_on,e.note,e.created_at,e.idempotency_key,e.payload_sha256)
     IS NOT DISTINCT FROM
     (a.amount_cents,a.spent_on,a.note,a.created_at,a.idempotency_key,a.payload_sha256)) <> 2
 THEN RAISE EXCEPTION 'snapshot mismatch'; END IF;
END $$;
SELECT 'PASS two matching snapshots and distinct case-sensitive keys';

CREATE FUNCTION pg_temp.reject(stmt text, expected text, cname text DEFAULT NULL)
RETURNS void LANGUAGE plpgsql AS $$
DECLARE actual text;
BEGIN
 BEGIN
    EXECUTE stmt;
 EXCEPTION WHEN OTHERS THEN
    GET STACKED DIAGNOSTICS actual = CONSTRAINT_NAME;
    IF SQLSTATE <> expected OR (cname IS NOT NULL AND actual IS DISTINCT FROM cname)
    THEN RAISE; END IF;
    RAISE NOTICE 'PASS % % %', SQLSTATE, actual, stmt;
    RETURN;
 END;
 RAISE EXCEPTION 'accepted invalid statement %',stmt;
END $$;

DO $$
DECLARE t text; n int;
BEGIN
 FOREACH t IN ARRAY ARRAY['expenses','expense_audit'] LOOP
    FOREACH n IN ARRAY ARRAY[-1,0,100000001] LOOP
        PERFORM pg_temp.reject(format('UPDATE %I SET amount_cents=%s',t,n),'23514',t||'_amount_cents_positive');
    END LOOP;
    PERFORM pg_temp.reject(format('UPDATE %I SET amount_cents=NULL',t),'23502');
    PERFORM pg_temp.reject(format('UPDATE %I SET spent_on=current_date+3',t),'23514',t||'_spent_on_not_future');
    PERFORM pg_temp.reject(format('UPDATE %I SET note=repeat(''x'',201)',t),'22001');
    PERFORM pg_temp.reject(format('UPDATE %I SET note=chr(11)||''x''',t),'23514',t||'_note_trimmed');
    PERFORM pg_temp.reject(format('UPDATE %I SET note=''''',t),'23514',t||'_note_length');
    PERFORM pg_temp.reject(format('UPDATE %I SET payload_sha256=''Z''',t),'23514',t||'_payload_sha256_format');
    PERFORM pg_temp.reject(format('UPDATE %I SET idempotency_key=''!''',t),'23514',t||'_idempotency_key_format');
 END LOOP;
END $$;
SELECT pg_temp.reject('INSERT INTO expenses SELECT ''00000000-0000-0000-0000-000000000003'',idempotency_key,payload_sha256,amount_cents,spent_on,note,created_at FROM expenses LIMIT 1','23505','expenses_idempotency_key_unique');
SELECT pg_temp.reject('INSERT INTO expense_audit(expense_id,event_type,amount_cents,spent_on,note,idempotency_key,payload_sha256,created_at) SELECT expense_id,event_type,amount_cents,spent_on,note,idempotency_key,payload_sha256,created_at FROM expense_audit LIMIT 1','23505','expense_audit_expense_event_unique');
SELECT pg_temp.reject('INSERT INTO expense_audit(expense_id,event_type,amount_cents,spent_on,idempotency_key,payload_sha256) VALUES (''00000000-0000-0000-0000-000000000099'',''expense_created'',1,''2020-01-01'',''x'',repeat(''a'',64))','23503','expense_audit_expense_id_fkey');
SELECT pg_temp.reject('DELETE FROM expenses','23503','expense_audit_expense_id_fkey');
ROLLBACK;
