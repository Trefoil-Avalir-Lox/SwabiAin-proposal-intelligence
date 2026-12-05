import os
import sys
import tempfile
from pathlib import Path

import pytest

SOLUTION = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOLUTION))
_tmp = tempfile.mkdtemp(prefix="pi-test-")
os.environ["PI_DB"] = str(Path(_tmp) / "test.db")

from server.pi_core import indexer, policy  # noqa: E402
from server.pi_core.config import load_bundles  # noqa: E402
from server.pi_core.db import connect  # noqa: E402


@pytest.fixture(scope="session")
def indexed():
    return indexer.reindex(force=True)


@pytest.fixture(scope="session")
def conn(indexed):
    return connect()


@pytest.fixture(scope="session")
def roles():
    """Personas derived from data: 'own' sees an account as own team, 'foreign' is another account team."""
    accounts = [b for b in load_bundles() if b.account]
    personas = policy.list_personas()
    for acc in accounts:
        own = next((p for p in personas if p.get("team") == acc.account), None)
        foreign = next((p for p in personas if p.get("team") in {a.account for a in accounts if a is not acc}), None)
        if own and foreign:
            return {"bundle": acc.id, "own": own["id"], "foreign": foreign["id"]}
    pytest.skip("policy config has no own/foreign account personas")


@pytest.fixture(autouse=True)
def _reset_selection():
    yield
    c = connect()
    c.execute("DELETE FROM selection")
    c.execute("DELETE FROM selection_meta")
