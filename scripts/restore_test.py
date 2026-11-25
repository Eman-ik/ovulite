"""SRS REL-13: restore a backup into a database of its own, compare it with its source, and time it. Run each term.

    python scripts/restore_test.py --dump <file.dump> --port 15460 --user ovulite_admin --password-file .devdb/admin.pw [--source ovulite_dev]

The restored database is named restore_test_<time> and dropped afterwards, unless --keep. With --source every table's rows are counted in both.
Exit 0: restored, the counts equal, within 4 hours. Nothing but that new database is written.
"""
import argparse
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

LIMIT_HOURS = 4


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--dump", required=True, type=Path)
    a.add_argument("--host", default="127.0.0.1")
    a.add_argument("--port", default="5432")
    a.add_argument("--user", required=True)
    a.add_argument("--password-file", type=Path)
    a.add_argument("--source", help="the database the dump was made from, to compare every table's rows")
    a.add_argument("--bin", default="", help="the folder of psql and pg_restore, when they are not on the PATH")
    a.add_argument("--keep", action="store_true")
    o = a.parse_args()
    env = {**os.environ, **({"PGPASSWORD": o.password_file.read_text().strip()} if o.password_file else {})}
    tool = lambda name: str(Path(o.bin) / name) if o.bin else name  # noqa: E731
    where = ["-h", o.host, "-p", str(o.port), "-U", o.user]

    def sql(database: str, statement: str) -> str:
        return subprocess.run([tool("psql"), *where, "-d", database, "-At", "-c", statement], env=env, check=True, capture_output=True, text=True).stdout.strip()

    def counts(database: str) -> dict[str, int]:
        tables = sql(database, "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' AND table_type = 'BASE TABLE' ORDER BY 1").split()
        return {t: int(sql(database, f'SELECT count(*) FROM "{t}"')) for t in tables}

    made = f"restore_test_{datetime.now():%Y%m%d%H%M%S}"
    sql("postgres", f'CREATE DATABASE "{made}"')
    try:
        started = time.time()
        done = subprocess.run([tool("pg_restore"), *where, "-d", made, "--no-owner", "--exit-on-error", str(o.dump)], env=env, capture_output=True, text=True)
        took = time.time() - started
        if done.returncode:
            print("RESTORE FAILED:", done.stderr.strip()[:400])
            return 1
        restored = counts(made)
        print(f"restored {o.dump.name}: {len(restored)} tables, {sum(restored.values()):,} rows in {took:.1f} s (limit {LIMIT_HOURS} hours); migration {sql(made, 'SELECT version_num FROM alembic_version')}")
        if o.source:
            live = counts(o.source)
            differ = {t: (restored.get(t), live.get(t)) for t in {*restored, *live} if restored.get(t) != live.get(t)}
            print("every table's rows equal the source's" if not differ else f"DIFFERENT: {differ}")
            if differ:
                return 1
        return 0 if took <= LIMIT_HOURS * 3600 else 1
    finally:
        if not o.keep:
            sql("postgres", f'DROP DATABASE IF EXISTS "{made}"')


if __name__ == "__main__":
    sys.exit(main())
