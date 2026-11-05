"""Create (or re-create) ovulite_qa, the copy of the development database that the live e2e checks write into.

Run from the repository root with the .devdb cluster started:

    backend/venv/Scripts/python.exe backend/tests/e2e/make_qa_db.py

It copies ovulite_dev with CREATE DATABASE ... TEMPLATE (nothing may be connected to ovulite_dev while it runs) and adds
an inactive marker account, qa_e2e_marker. The e2e checks refuse to write unless they find that account, so they can
never run against ovulite_dev itself.

It uses the .devdb cluster unless the OVULITE_QA_* variables name another. CI sets them for its throwaway PostgreSQL service.
"""
import os
from pathlib import Path

import psycopg2

REPO = Path(__file__).resolve().parents[3]
DEVDB = REPO / ".devdb"
HOST = os.environ.get("OVULITE_QA_HOST", "127.0.0.1")
PORT = int(os.environ.get("OVULITE_QA_PORT", "15460"))
ADMIN_USER = os.environ.get("OVULITE_QA_ADMIN_USER", "ovulite_admin")
MARKER = "qa_e2e_marker"


def password(variable: str, name: str) -> str:
    return os.environ.get(variable) or (DEVDB / name).read_text(encoding="ascii").strip()


def main() -> None:
    admin = psycopg2.connect(host=HOST, port=PORT, user=ADMIN_USER,
                             password=password("OVULITE_QA_ADMIN_PASSWORD", "admin.pw"), dbname="postgres")
    admin.autocommit = True
    with admin.cursor() as cur:
        cur.execute("DROP DATABASE IF EXISTS ovulite_qa")
        cur.execute("CREATE DATABASE ovulite_qa TEMPLATE ovulite_dev OWNER ovulite_dev")
    admin.close()

    qa = psycopg2.connect(host=HOST, port=PORT, user="ovulite_dev",
                          password=password("OVULITE_QA_APP_PASSWORD", "app.pw"), dbname="ovulite_qa")
    with qa, qa.cursor() as cur:
        cur.execute("SELECT organization_id FROM organizations WHERE slug = 'ovulite-default'")
        (organization_id,) = cur.fetchone()
        # An account nobody can sign in to: the hash is not a valid password hash, and it is inactive.
        cur.execute("INSERT INTO users (username, password_hash, role, full_name, active, organization_id) "
                    "VALUES (%s, 'not-a-password-hash', 'viewer', 'QA database marker', false, %s)",
                    (MARKER, organization_id))
        cur.execute("SELECT count(*) FROM et_transfers")
        (transfers,) = cur.fetchone()
    qa.close()
    print(f"ovulite_qa created from ovulite_dev ({transfers} transfers) with the marker account {MARKER}")


if __name__ == "__main__":
    main()
