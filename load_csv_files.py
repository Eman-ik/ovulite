#!/usr/bin/env python3
"""
Load CSV files from docs/dataset/ into the Ovulite system.
Authenticates as admin and imports multiple CSV files.

RETIRED. It uploaded New_Records_ET Summary - ET Data.csv, a synthetic resample of the real sheet, as if it were
data; the /import/csv route it calls now answers 410. Running it exits with a message.
"""

import sys

import requests
import json
from pathlib import Path

RETIRED = (
    "Retired: this script uploaded the synthetic New_Records file as real transfers, and /import/csv no longer "
    "accepts CSV. Load the data with backend/scripts/import_ovulite_datasets.py instead.")

BASE_URL = "http://localhost:8000"
CREDENTIALS = {
    "username": "admin",
    "password": "ovulite2026"
}

CSV_FILES = [
    "docs/dataset/New_Records_ET Summary - ET Data.csv",
]

def get_auth_token():
    """Login and get bearer token."""
    print("🔐 Authenticating...")
    response = requests.post(
        f"{BASE_URL}/auth/login",
        data=CREDENTIALS,
        timeout=10
    )
    
    if response.status_code != 200:
        print(f"❌ Login failed: {response.status_code}")
        print(response.text)
        return None
    
    data = response.json()
    token = data.get("access_token")
    print(f"✅ Authenticated successfully")
    return token

def import_csv_file(token, csv_path):
    """Upload and import a CSV file."""
    print(f"\n📤 Importing: {csv_path}")
    
    # Check if file exists
    if not Path(csv_path).exists():
        print(f"❌ File not found: {csv_path}")
        return False
    
    # Read and upload file
    with open(csv_path, 'rb') as f:
        files = {'file': (Path(csv_path).name, f, 'text/csv')}
        headers = {'Authorization': f'Bearer {token}'}
        
        try:
            response = requests.post(
                f"{BASE_URL}/import/csv",
                headers=headers,
                files=files,
                timeout=30
            )
        except requests.Timeout:
            print(f"⏱️  Request timeout - import may still be processing")
            return False
    
    if response.status_code != 200:
        print(f"❌ Import failed: {response.status_code}")
        print(response.text)
        return False
    
    # Success
    data = response.json()
    rows_read = data.get('rows_read', 0)
    rows_ingested = data.get('rows_ingested', 0)
    rows_skipped = data.get('rows_skipped', 0)
    
    print(f"✅ Import completed:")
    print(f"   Rows read: {rows_read}")
    print(f"   Rows ingested: {rows_ingested}")
    print(f"   Rows skipped: {rows_skipped}")
    
    if data.get('errors'):
        print(f"⚠️  Errors: {len(data['errors'])} errors found")
        for err in data['errors'][:5]:  # Show first 5
            print(f"   - {err}")
    
    return True

def verify_import():
    """Check total records in database."""
    print("\n📊 Verifying import...")
    try:
        response = requests.get(f"{BASE_URL}/transfers/?page_size=1")
        if response.status_code == 200:
            data = response.json()
            total = data.get('total', 0)
            print(f"✅ Total transfers in database: {total}")
            return total
    except Exception as e:
        print(f"⚠️  Could not verify: {e}")
    return None

def main():
    sys.exit(RETIRED)

if __name__ == "__main__":
    main()
