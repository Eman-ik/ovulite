"""SRS MAINT-1 (Phase 5b): the modules stay apart, so a change to one does not require changes to unrelated ones.

Backend: a router (`app/api/<module>.py`) never imports another router, and nothing below the routers (services, models,
schemas, authentication, middleware) imports a router: what two modules share lives in a service. Before Phase 5b,
eight routers took private helpers from others (the transfer's name, the pregnancy-result reader, the invitation
digest, the correction rows) and three services reached back into routers; they moved into services.

Frontend: a feature (`src/features/<module>/`) imports another feature only through the shared pieces listed in
`SHARED`, each offered on purpose (table columns, a status panel, the results panel). A new crossing fails here until
it is added to the list deliberately, or the piece moves to `src/components/` or `src/lib/`.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "backend" / "app"
FEATURES = ROOT / "frontend" / "src" / "features"

SHARED = {
    "activity": {"dashboard/roleScope"},
    "analytics": {"lab/IvfBatchPages"},  # the laboratory funnel drawn on the batch page and in analytics
    "animals": {"embryos/embryoColumns", "lab/labColumns", "transfers/transferColumns"},
    "auth": {"landing/ResultsPanel"},  # the viewer's welcome shows the public results panel
    "farms": {"lab/labColumns", "orders/OrdersPages", "recipients/recipientColumns", "transfers/transferColumns"},
    "lab": {"embryos/embryoColumns"},
    "opu": {"lab/labColumns"},
    # The completeness view beside the data issues (FR7.25), and the operators' comparison on the QC page (FR8.4).
    "quality": {"analytics/FairComparisons"},
    "recipients": {"animals/AnimalStatusPanel", "animals/AnimalIdentity", "pregnancy/checks", "transfers/transferColumns"},
    "transfers": {"pregnancy/checks"},
}


def _imports(path: Path) -> list[str]:
    return re.findall(r"^\s*(?:from|import)\s+(app\.api\.[a-z_]+)", path.read_text(encoding="utf-8"), re.M)


def test_maint_1_no_router_imports_another_and_nothing_below_imports_a_router():
    crossings = []
    for path in (APP / "api").glob("*.py"):
        crossings += [f"{path.name} -> {m}" for m in _imports(path) if m != f"app.api.{path.stem}"]
    for layer in ("services", "models", "schemas", "auth", "middleware"):
        for path in (APP / layer).rglob("*.py"):
            crossings += [f"{layer}/{path.name} -> {m}" for m in _imports(path)]
    assert crossings == []


def test_maint_1_a_feature_uses_another_only_through_its_shared_pieces():
    crossings = set()
    for path in FEATURES.rglob("*.ts*"):
        own = path.relative_to(FEATURES).parts[0]
        for other in re.findall(r'from "@/features/([a-z-]+/[A-Za-z]+)"', path.read_text(encoding="utf-8")):
            if not other.startswith(f"{own}/") and other not in SHARED.get(own, set()):
                crossings.add(f"{own} -> {other}")
    assert crossings == set(), "a new crossing between features: share it on purpose (SHARED) or move it to components"


def test_maint_1_the_rule_catches_a_crossing(tmp_path):
    router = tmp_path / "probe.py"
    router.write_text("from app.api.transfers import router\n", encoding="utf-8")
    assert _imports(router) == ["app.api.transfers"]
