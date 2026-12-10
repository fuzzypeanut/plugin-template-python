"""`fp-plugin-api migrate`: apply migrations/*.sql in name order, once each, in one transaction.
Runs as the plugin's migration role. A changed, already-applied file is an error: add a new file."""
import hashlib
from pathlib import Path

import asyncpg

CREATE = """CREATE TABLE IF NOT EXISTS plugin_migrations (
    version text PRIMARY KEY,
    checksum text NOT NULL,
    applied_at timestamptz NOT NULL DEFAULT clock_timestamp())"""


def load(directory: Path) -> list[tuple[str, str]]:
    """Read every migration as (file name, SQL), in name order."""
    return [(path.name, path.read_text(encoding="utf-8")) for path in sorted(directory.glob("*.sql"))]


async def migrate(db: asyncpg.Connection, migrations: list[tuple[str, str]]) -> list[str]:
    applied = []
    async with db.transaction():
        await db.execute("SELECT pg_advisory_xact_lock(hashtext('fp-plugin-migrations'))")
        await db.execute(CREATE)
        rows = await db.fetch("SELECT version, checksum FROM plugin_migrations")
        done = {row["version"]: row["checksum"] for row in rows}
        for name, text in migrations:
            checksum = hashlib.sha256(text.encode()).hexdigest()
            if name in done:
                if done[name] != checksum:
                    raise RuntimeError(f"Applied migration {name} was changed; add a new migration instead")
                continue
            await db.execute(text)
            await db.execute("INSERT INTO plugin_migrations (version, checksum) VALUES ($1, $2)", name, checksum)
            applied.append(name)
    return applied
