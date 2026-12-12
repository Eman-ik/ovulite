"""The review's P2 phase 2 (DEC-187): client orders in the vet's and the lab's menus, a tank named once, the words
sent to a client kept, one way to edit OPU and IVF records.

The words kept with "Client told" are tested with the rest of the left-over embryos in test_order_follow_up.py.
"""
from __future__ import annotations

from pathlib import Path

from app.models.embryo_bank import StorageLocation, tank_name

FRONTEND = Path(__file__).resolve().parents[3] / "frontend" / "src"


def test_a_tank_is_named_once():
    assert tank_name("1") == "Tank 1"
    assert tank_name("Tank 1") == "Tank 1"
    assert tank_name("tank-B") == "tank-B"
    assert tank_name("Dewar 2") == "Tank Dewar 2"
    place = StorageLocation(tank="Tank 3", canister="A", cane="2", position="5")
    assert place.label == "Tank 3 · Canister A · Cane 2 · Straw 5"
    rule = (FRONTEND / "lib" / "tankName.ts").read_text(encoding="utf-8")
    assert 'startsWith("tank")' in rule  # the screen's rule is the server's


def test_the_vet_and_the_lab_have_client_orders_in_their_menus():
    nav = (FRONTEND / "app" / "navigation.ts").read_text(encoding="utf-8")
    menus = nav[nav.index("export const ROLE_MENUS"):]
    for role in ("embryologist", "veterinarian"):
        start = menus.index(f"  {role}: [")
        end = menus.index("\n  ],", start)
        assert 'path: "/orders"' in menus[start:end], role
