"""The legacy loaders and demo scripts are gone, and must not come back (repository clean-up, 14 November 2026).

They read stale exports (482 of the workbook's 931 transfers), loaded the synthetic New_Records file as real
transfers, or invented demonstration values around real records, with nothing to tell those rows apart from the
imported ones. The root loaders were deleted on 1 November 2026; the retired CSV loader, the demo seeder, the demo
prediction generator and their guard on 14 November. The one importer is backend/scripts/import_ovulite_datasets.py.
"""
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize("path", [
    "load_all_data.py",
    "load_csv_files.py",
    "backend/scripts/ingest_et_data.py",
    "backend/scripts/seed_demo_data.py",
    "backend/scripts/generate_predictions.py",
    "backend/app/services/real_data_guard.py",
])
def test_retired_loaders_and_demo_scripts_are_gone(path):
    assert not (REPO / path).exists()


def test_the_one_importer_remains():
    assert (REPO / "backend/scripts/import_ovulite_datasets.py").is_file()
