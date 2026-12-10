---
name: add-migration
description: Change the plugin's PostgreSQL schema safely with a new forward-only migration, keeping tenant scoping, the runtime role model and upgrade compatibility. Use for any table, column, index or constraint change.
---

# Add a migration

## Rules

- New file `backend/migrations/NNNN_description.sql`, next number in sequence, four digits. Never edit or
  rename a migration that has been committed to `main`: installations have already applied it.
- Additive by default (`expand`): new tables, nullable columns or columns with defaults, new indexes. Old and
  new code must both work against the migrated schema during an upgrade.
- Every table carries `organization text NOT NULL` and has it in its primary key or a unique constraint.
  Personal data also carries `subject uuid NOT NULL`.
- Do not `GRANT`, `REVOKE` or name roles. Default privileges give the runtime role DML on new tables.
- No extensions that need superuser, no `CREATE SCHEMA`, no cross-database references.
- The runner applies all pending files in one transaction, so `CREATE INDEX CONCURRENTLY` and other
  statements that cannot run in a transaction are not supported. Use a plain `CREATE INDEX`; if a table is
  too big for that, change the runner deliberately and test it, rather than working around it.
- Keep binary content out of the database.

## Steps

1. Write the migration.
2. Set `plugin.json` `services[0].migration.targetRevision` to the new number (for example `"0002"`).
3. Update the queries and types that use the changed tables.
4. Tests: the service test migrates a fresh database. If the change transforms existing data, add a
   service-test step that inserts rows the old way (as the migration role, before running the new
   migration) and asserts they read correctly afterwards.
5. Run `bash tests/run.sh`.

## Destructive changes (drop, rename, type narrowing)

Do these in two releases: first stop using the old structure (expand), then remove it in a later version. If
a single-step destructive change is unavoidable:
- set `upgrade.strategy` to `"maintenance"` and narrow `upgrade.from` to the versions you tested
- document backup and a tested restore or forward-recovery procedure in the release notes
- expect an operator to approve it explicitly
