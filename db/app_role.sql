-- Run once as the database owner, after the migrations. Do not commit a real password.
-- Cloud Run connects as bookfinder_app, not as the owner.
-- The role can read and insert, and it can append a later line to a session.
-- It cannot update any other table. It can delete a nomination, and in passages only a
-- member's saved description (source member_saved), when the member deletes a book from the shelf.
-- Open Library descriptions and the member's typed requests in passages cannot be deleted.

CREATE ROLE bookfinder_app LOGIN PASSWORD 'replace-me';
GRANT CONNECT ON DATABASE neondb TO bookfinder_app;
GRANT USAGE ON SCHEMA public TO bookfinder_app;
GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA public TO bookfinder_app;
GRANT UPDATE ON sessions TO bookfinder_app;
GRANT DELETE ON nominations, passages TO bookfinder_app;
-- Row-level security narrows the passages DELETE grant to saved descriptions.
-- The owner is not bound by these policies.
ALTER TABLE passages ENABLE ROW LEVEL SECURITY;
CREATE POLICY app_reads_passages ON passages FOR SELECT TO bookfinder_app USING (true);
CREATE POLICY app_adds_passages ON passages FOR INSERT TO bookfinder_app WITH CHECK (true);
CREATE POLICY app_deletes_saved_descriptions ON passages FOR DELETE TO bookfinder_app
    USING (source = 'member_saved');
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO bookfinder_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT, INSERT ON TABLES TO bookfinder_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO bookfinder_app;
