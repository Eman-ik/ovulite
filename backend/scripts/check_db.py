#!/usr/bin/env python
import os
import sys

import psycopg2

# The connection comes from DATABASE_URL: the published database password is no longer kept here (security review P7).
DATABASE_URL = os.getenv("DATABASE_URL", "").replace("postgresql+psycopg2://", "postgresql://")
if not DATABASE_URL:
    sys.exit("Set DATABASE_URL to the database to inspect.")

try:
    conn = psycopg2.connect(DATABASE_URL)
    cursor = conn.cursor()

    print('Current Users in Database')
    print('='*60)

    cursor.execute('SELECT user_id, username, email, role, active FROM users ORDER BY user_id')
    result = cursor.fetchall()

    if not result:
        print('No users found!')
    else:
        for uid, username, email, role, active in result:
            status = 'ACTIVE' if active else 'inactive'
            print(f'{uid}. {username:15} | {role:15} | {status:8}')
            
    cursor.close()
    conn.close()
    print('\n✓ Database check complete')
except Exception as e:
    print(f'Error: {e}')
