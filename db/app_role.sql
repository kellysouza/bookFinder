-- Run once as the database owner, after the migrations. Do not commit a real password.
-- Cloud Run connects as bookfinder_app, not as the owner.
-- The role can read and insert, and it can append a later line to a session.
-- It cannot update any other table. It can delete only a nomination and that nomination's
-- saved description in passages, when the member deletes it from the nominations list.
-- The row-level policies below hold DELETE on passages to member_saved rows. The owner
-- bypasses them, so migrations, seeds and scripts run as the owner are unaffected.

CREATE ROLE bookfinder_app LOGIN PASSWORD 'replace-me';
GRANT CONNECT ON DATABASE neondb TO bookfinder_app;
GRANT USAGE ON SCHEMA public TO bookfinder_app;
GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA public TO bookfinder_app;
GRANT UPDATE ON sessions TO bookfinder_app;
GRANT DELETE ON nominations, passages TO bookfinder_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO bookfinder_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT, INSERT ON TABLES TO bookfinder_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO bookfinder_app;

ALTER TABLE passages ENABLE ROW LEVEL SECURITY;
CREATE POLICY passages_app_read ON passages FOR SELECT TO bookfinder_app USING (true);
CREATE POLICY passages_app_insert ON passages FOR INSERT TO bookfinder_app WITH CHECK (true);
CREATE POLICY passages_app_delete_saved ON passages FOR DELETE TO bookfinder_app
    USING (source = 'member_saved');
