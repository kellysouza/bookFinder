-- Run once in the Neon SQL Editor as the database owner (neondb_owner), on the
-- production branch, database neondb. Replace PASTE_PASSWORD_HERE first, and do
-- not commit the real password. Cloud Run connects as bookfinder_app, not as the owner.
-- Each table gets only the operations db/queries.py runs on it. Ids are identity
-- columns, so no sequence grant is needed. The role is made with SQL, so Neon does
-- not add it to neon_superuser.

CREATE ROLE bookfinder_app WITH LOGIN PASSWORD 'PASTE_PASSWORD_HERE';
GRANT CONNECT ON DATABASE neondb TO bookfinder_app;
GRANT USAGE ON SCHEMA public TO bookfinder_app;

GRANT SELECT, INSERT ON authors, authorships, works, offerings TO bookfinder_app;
GRANT SELECT, INSERT ON sessions TO bookfinder_app;
GRANT UPDATE ON sessions TO bookfinder_app;
GRANT INSERT ON searches TO bookfinder_app;
GRANT SELECT ON meeting TO bookfinder_app;
GRANT SELECT, INSERT, DELETE ON nominations, passages TO bookfinder_app;

-- The app may delete only a saved description from passages, never an Open Library
-- description or a line the member typed. The owner bypasses these policies, so
-- migrations, seeds and scripts run as the owner are unaffected.
ALTER TABLE passages ENABLE ROW LEVEL SECURITY;
CREATE POLICY passages_app_read ON passages FOR SELECT TO bookfinder_app USING (true);
CREATE POLICY passages_app_insert ON passages FOR INSERT TO bookfinder_app WITH CHECK (true);
CREATE POLICY passages_app_delete_saved ON passages FOR DELETE TO bookfinder_app
    USING (source = 'member_saved');

-- Check: each table and what bookfinder_app may do on it.
SELECT table_name, string_agg(privilege_type, ', ' ORDER BY privilege_type) AS allowed
FROM information_schema.role_table_grants
WHERE grantee = 'bookfinder_app'
GROUP BY table_name
ORDER BY table_name;
