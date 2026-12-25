"""Exercise both migrations in a temporary schema using PostgreSQL psql."""
import os
from pathlib import Path
import subprocess
from uuid import uuid4


def main():
    folder = Path(__file__).parent
    schema = "migration_" + uuid4().hex
    psql = ["psql", "-X", "-v", "ON_ERROR_STOP=1"]
    if not os.environ.get("PGDATABASE"):
        psql = ["docker", "compose", "exec", "-T", "db", *psql, "-U", "kirimcerdas", "-d", "kirimcerdas"]

    def run(sql):
        if os.environ.get("PGDATABASE"):
            import psycopg
            with psycopg.connect(autocommit=True) as conn:
                conn.execute(sql)
            return
        return subprocess.run(psql + ["-Atq"], input=sql, text=True, capture_output=False, check=True)

    run(f"CREATE SCHEMA {schema};")
    try:
        check = """
            DO $$ BEGIN
                IF (SELECT count(*) FROM information_schema.tables
                    WHERE table_schema = current_schema()) <> %d THEN
                    RAISE EXCEPTION 'unexpected table count';
                END IF;
            END $$;
        """
        run(f"SET search_path TO {schema};" + (folder / "001_up.sql").read_text() + check % 8)
        run(f"SET search_path TO {schema};" + (folder / "002_up.sql").read_text() + check % 10)
        run(f"SET search_path TO {schema};" + (folder / "003_up.sql").read_text())
        run(f"SET search_path TO {schema};" + (folder / "003_down.sql").read_text())
        run(f"SET search_path TO {schema};" + (folder / "002_down.sql").read_text() + check % 8)
        run(f"SET search_path TO {schema};" + (folder / "001_down.sql").read_text() + check % 0)
    finally:
        run(f"DROP SCHEMA {schema} CASCADE;")


if __name__ == "__main__":
    main()
