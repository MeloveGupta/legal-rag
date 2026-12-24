"""Applies the SQL files in ``migrations`` in order, each one once."""

from importlib import resources

from pramaan.store import Pool


def migrate(pool: Pool) -> list[str]:
    folder = resources.files("pramaan") / "migrations"
    files = sorted((f for f in folder.iterdir() if f.name.endswith(".sql")), key=lambda f: f.name)
    applied = []
    with pool.connection() as conn:
        # Held until the transaction ends, so two runs cannot overlap.
        conn.execute("select pg_advisory_xact_lock(727262)")
        conn.execute("create table if not exists migrations (name text primary key)")
        done = {row[0] for row in conn.execute("select name from migrations")}
        for file in files:
            if file.name not in done:
                conn.execute(file.read_text("utf-8"))
                conn.execute("insert into migrations (name) values (%s)", (file.name,))
                applied.append(file.name)
    return applied
