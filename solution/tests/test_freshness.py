"""Auto-reindex on file changes / registry changes, and freshness metadata. Uses an isolated
temporary bundle + registry + DB so the real index is untouched."""
import os
import time
from pathlib import Path

import pytest

from server.pi_core import service

FM = """---
type: Portfolio Item
title: "{title}"
description: {desc}
tags: [test]
sensitivity: internal
generated: {{ by: test, at: 2026-01-01T00:00:00Z }}
stale_after: {stale}
---
"""


def _write(p: Path, text: str):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    t = time.time() + 2  # make sure mtime differs from the previous write
    os.utime(p, (t, t))


def _concept(root, cid, title, body, stale="2099-01-01T00:00:00Z"):
    _write(root / f"{cid}.md", FM.format(title=title, desc=f"{title} description", stale=stale) + body)


@pytest.fixture
def sandbox(tmp_path, monkeypatch, indexed):
    b = tmp_path / "bundles" / "demo"
    _write(b / "index.md", "---\nokf_version: \"0.2\"\n---\n# Items\n\n* [Alpha](items/alpha.md) - The alpha item.\n")
    _write(b / "log.md", "# Bundle Update Log\n\n## 2026-03-04\n* created\n\n## 2026-01-01\n* init\n")
    _concept(b, "items/alpha", "Alpha", "Alpha mentions zebrafish. See [Beta](beta.md).\n")
    _concept(b, "items/beta", "Beta", "Beta is old.\n", stale="2020-01-01T00:00:00Z")
    reg = tmp_path / "bundles.yaml"
    reg.write_text("bundles_root: bundles\nbundles:\n  - id: portfolio/demo\n    path: demo\n    group: portfolio\n")
    monkeypatch.setenv("PI_DB", str(tmp_path / "sandbox.db"))
    monkeypatch.setenv("PI_BUNDLES_YAML", str(reg))
    monkeypatch.setenv("PI_REINDEX_INTERVAL", "0")
    return {"root": b, "reg": reg, "tmp": tmp_path}


def _refs(persona, q):
    return [r["ref"] for r in service.search(persona, q)["results"]]


def test_auto_reindex_on_change_add_delete(sandbox, roles):
    p, b = roles["own"], sandbox["root"]
    assert _refs(p, "zebrafish") == ["portfolio/demo:items/alpha"]
    # edit
    _concept(b, "items/alpha", "Alpha", "Alpha now mentions quokka.\n")
    assert _refs(p, "quokka") == ["portfolio/demo:items/alpha"]
    assert _refs(p, "zebrafish") == []
    # add
    _concept(b, "items/gamma", "Gamma", "Gamma links [Alpha](alpha.md) and talks about narwhal.\n")
    assert _refs(p, "narwhal") == ["portfolio/demo:items/gamma"]
    assert "items/gamma" in {x["id"] for x in service.get_links(p, "portfolio/demo", "items/alpha")["incoming"]}
    # delete
    (b / "items" / "gamma.md").unlink()
    assert _refs(p, "narwhal") == []
    assert service.open_concept(p, "portfolio/demo", "items/gamma")["error"] == "not_found"


def test_registering_a_bundle_needs_no_code(sandbox, roles):
    p, tmp = roles["own"], sandbox["tmp"]
    nb = tmp / "bundles" / "extra"
    _write(nb / "index.md", "# X\n")
    _concept(nb, "overview/x", "Extra overview", "Platypus content.\n")
    with open(sandbox["reg"], "a") as f:
        f.write("  - id: portfolio/extra\n    path: extra\n    group: portfolio\n")
    ids = {b["id"] for b in service.list_bundles(p)}
    assert ids == {"portfolio/demo", "portfolio/extra"}
    assert _refs(p, "platypus") == ["portfolio/extra:overview/x"]


def test_freshness_metadata(sandbox, roles):
    p = roles["own"]
    card = next(b for b in service.list_bundles(p) if b["id"] == "portfolio/demo")
    assert card["last_update"] == "2026-03-04"  # newest log.md entry
    assert card["stale_count"] == 1 and card["size_visible"] == 2
    assert card["last_generated"].startswith("2026-01-01")
    hit = service.search(p, "Beta old")["results"][0]
    assert hit["id"] == "items/beta" and hit["stale"] is True
    assert service.open_concept(p, "portfolio/demo", "items/beta")["stale"] is True
