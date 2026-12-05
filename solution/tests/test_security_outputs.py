import csv
import io
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server.api import app
from server.pi_core import service, workspace
from server.pi_core.db import connect


@pytest.fixture
def reference_bundle(tmp_path, monkeypatch, roles):
    root = tmp_path / "bundles" / "example"
    bundle = roles["bundle"]
    registry = tmp_path / "bundles.yaml"
    registry.write_text(
        f"bundles_root: bundles\nbundles:\n  - id: {bundle}\n    path: example\n"
        f"    group: account\n    account: {bundle.rsplit('/', 1)[-1]}\n",
        encoding="utf-8",
    )
    (root / "glossary").mkdir(parents=True)
    (root / "people").mkdir()
    (root / "glossary" / "guide.md").write_text(
        """---
title: Example guide
sensitivity: internal
sources:
  - ../people/hidden.md
  - id: hidden-note
    path: ../people/hidden.md
    title: Private title
  - id: public-note
    resource: /public.md
    title: Public source
---
Ordinary prose and [visible label](../public.md).
See [privatelabelmarker](../people/old-hidden.md) and [property label](../people/hidden).
Read the [private folder label](../people/index.md), or the [glossary here](index.md).
References.[^hidden-note][^public-note]

[^hidden-note]: Private title

    hiddencontinuationmarker
[^public-note]: Public source
""",
        encoding="utf-8",
    )
    (root / "people" / "hidden.md").write_text(
        "---\ntitle: Private title\nsensitivity: internal\naliases: [people/old-hidden]\n---\nPrivate body.",
        encoding="utf-8",
    )
    (root / "public.md").write_text(
        "---\ntitle: Public source\nsensitivity: public\n---\nPublic body.",
        encoding="utf-8",
    )
    monkeypatch.setenv("PI_DB", str(tmp_path / "index.db"))
    monkeypatch.setenv("PI_BUNDLES_YAML", str(registry))
    monkeypatch.setenv("PI_REINDEX_INTERVAL", "0")
    return bundle


def test_hidden_references_never_reach_outputs_or_search(reference_bundle, roles):
    bundle = reference_bundle
    own, foreign = roles["own"], roles["foreign"]
    raw = service.open_concept(own, bundle, "glossary/guide")
    assert "hiddencontinuationmarker" in raw["body"]
    assert len(raw["frontmatter"]["sources"]) == 3

    redacted = service.open_concept(foreign, bundle, "glossary/guide")
    assert "Ordinary prose" in redacted["body"]
    assert "[visible label](../public.md)" in redacted["body"]
    assert "[glossary here](index.md)" in redacted["body"]
    assert "[^public-note]: Public source" in redacted["body"]
    for hidden in ("people/", "hidden-note", "privatelabelmarker", "hiddencontinuationmarker", "Private title",
                   "private folder label"):
        assert hidden not in str(redacted)
    assert [source["id"] for source in redacted["frontmatter"]["sources"]] == ["public-note"]
    assert [link["id"] for link in service.get_links(foreign, bundle, "glossary/guide")["outgoing"]] == ["public"]
    assert service.open_concept(foreign, bundle, "people/old-hidden") == service.NOT_FOUND
    assert service.search(own, "privatelabelmarker")["results"]
    assert service.search(foreign, "privatelabelmarker")["results"] == []

    client = TestClient(app)
    response = client.get("/api/suggest", params={"persona": foreign, "q": "privatelabelmarker"})
    assert response.status_code == 200 and response.json() == []


def test_log_exports_keep_only_safe_persona_activity(reference_bundle, roles):
    bundle = reference_bundle
    own, foreign = roles["own"], roles["foreign"]
    service.open_concept(own, bundle, "people/hidden")
    service.open_concept(foreign, bundle, "glossary/guide")
    service.open_concept(foreign, bundle, "people/old-hidden")

    raw = connect().execute(
        "SELECT concept_id, reason FROM access_log WHERE persona=? AND decision='denied'", (foreign,)
    ).fetchall()
    assert {tuple(row) for row in raw} == {
        ("people/", "redacted_link"),
        ("people/hidden", "redacted_link"),
        ("people/hidden", "policy:no_matching_rule"),
    }

    client = TestClient(app)
    response = client.get("/api/log", params={"persona": foreign})
    rows = response.json()
    assert response.status_code == 200 and len(rows) == 2
    assert {row["persona"] for row in rows} == {foreign}
    assert {row["concept_id"] for row in rows} == {None, "glossary/guide"}
    assert all(row["query"] is None for row in rows)
    assert rows[0]["reason"] == "denied"
    download = client.get("/api/log", params={"persona": foreign, "format": "csv"})
    assert download.status_code == 200
    csv_rows = list(csv.DictReader(io.StringIO(download.text)))
    assert csv_rows == [{key: value or "" for key, value in row.items()} for row in rows]


@pytest.mark.parametrize("configured", [None, "unknown"])
def test_mcp_requires_explicit_registered_persona(tmp_path, monkeypatch, roles, configured):
    folder = tmp_path / "workspaces" / roles["own"]
    folder.mkdir(parents=True)
    if configured is None:
        monkeypatch.delenv("PI_WORKSPACE", raising=False)
    else:
        monkeypatch.setenv("PI_WORKSPACE", configured)
    server = Path(workspace.__file__).resolve().parents[1] / "mcp_server.py"
    result = subprocess.run([sys.executable, str(server)], cwd=folder, capture_output=True, timeout=10)
    assert result.returncode != 0
    assert b"registered persona" in result.stderr


def test_workspace_launcher_uses_the_generated_location(tmp_path, monkeypatch, roles):
    root = tmp_path / "workspaces"
    template = root / "_template"
    template.mkdir(parents=True)
    shutil.copyfile(workspace.WORKSPACES_DIR / "_template" / "opencode.json", template / "opencode.json")
    monkeypatch.setattr(workspace, "WORKSPACES_DIR", root)

    own = workspace.make_workspace(roles["own"])
    foreign = workspace.make_workspace(roles["foreign"])
    for path, persona in ((own, roles["own"]), (foreign, roles["foreign"])):
        config = json.loads((path / "opencode.json").read_text(encoding="utf-8"))
        assert config["mcp"]["servers"]["pi"]["environment"]["PI_WORKSPACE"] == persona
        assert config["permissions"][0] == {"action": "*", "resource": "*", "effect": "deny"}
        assert config["providers"]["openrouter"]["settings"]["apiKey"] == "{env:OPENROUTER_API_KEY}"

    calls = []
    monkeypatch.setattr(workspace.shutil, "which", lambda _: "opencode")
    monkeypatch.setattr(workspace.subprocess, "call", lambda args, **kw: calls.append((args, kw)) or 0)
    assert workspace.launch_workspace(own) == workspace.launch_workspace(foreign) == 0
    for (args, kwargs), path in zip(calls, (own, foreign)):
        assert args == ["opencode", "--standalone", str(path)]
        assert kwargs["cwd"] == path
        assert Path(kwargs["env"]["OPENCODE_DB"]).is_relative_to(path)


def test_workspace_launcher_finds_the_local_opencode_without_path(tmp_path, monkeypatch):
    executable_dir = tmp_path / "opencode-2.2.7"
    executable_dir.mkdir()
    executable = executable_dir / ("opencode.exe" if workspace.os.name == "nt" else "opencode")
    executable.touch()
    monkeypatch.setattr(workspace.sys, "prefix", str(tmp_path))
    monkeypatch.setattr(workspace.shutil, "which", lambda _: None)
    calls = []
    monkeypatch.setattr(workspace.subprocess, "call", lambda args, **kw: calls.append(args) or 0)

    assert workspace.launch_workspace(tmp_path) == 0
    assert calls == [[str(executable), "--standalone", str(tmp_path)]]


@pytest.fixture
def resolution_bundle(tmp_path, monkeypatch, roles):
    root = tmp_path / "bundles" / "example"
    bundle = roles["bundle"]
    registry = tmp_path / "bundles.yaml"
    registry.write_text(
        f"bundles_root: bundles\nbundles:\n  - id: {bundle}\n    path: example\n"
        f"    group: account\n    account: {bundle.rsplit('/', 1)[-1]}\n",
        encoding="utf-8",
    )
    (root / "glossary").mkdir(parents=True)
    (root / "people").mkdir()
    (root / "glossary" / "note.md").write_text(
        """---
title: Resolution note
sensitivity: internal
sources:
  - public.md
---
Root source, [team folder](../people/), [team index](../people/index.md).
Remark.[^pricing]

[^pricing]: Internal estimate remark
""",
        encoding="utf-8",
    )
    # Same relative path as the root source, to catch relative-first resolution.
    (root / "glossary" / "public.md").write_text(
        "---\ntitle: Glossary public\nsensitivity: public\n---\nNear body.", encoding="utf-8")
    (root / "public.md").write_text(
        "---\ntitle: Public source\nsensitivity: public\n---\nPublic body.", encoding="utf-8")
    # A concept named like the folder, to catch folder links resolved as concepts.
    (root / "people.md").write_text(
        "---\ntitle: People overview\nsensitivity: public\n---\nOverview.", encoding="utf-8")
    (root / "people" / "pricing.md").write_text(
        "---\ntitle: Pricing\nsensitivity: internal\naliases: [pricing]\n---\nPrivate pricing.",
        encoding="utf-8",
    )
    monkeypatch.setenv("PI_DB", str(tmp_path / "index.db"))
    monkeypatch.setenv("PI_BUNDLES_YAML", str(registry))
    monkeypatch.setenv("PI_REINDEX_INTERVAL", "0")
    return bundle


def test_reference_resolution_is_explicit(resolution_bundle, roles):
    bundle, foreign = resolution_bundle, roles["foreign"]
    assert service.open_concept(foreign, bundle, "people/pricing") == service.NOT_FOUND
    out = service.open_concept(foreign, bundle, "glossary/note")
    conn = connect()
    refs = {tuple(r) for r in conn.execute(
        "SELECT kind, key, dst FROM refs WHERE bundle=? AND src='glossary/note'", (bundle,))}
    # Frontmatter sources resolve from the bundle root, not next to the concept.
    assert ("source", None, "public") in refs
    # A footnote key that matches an alias is not a reference to that concept.
    assert ("footnote", "pricing", None) in refs
    assert "[^pricing]: Internal estimate remark" in out["body"]
    # Explicit folder links never become links to a same-named concept.
    targets = {r[0] for r in conn.execute(
        "SELECT dst FROM links WHERE bundle=? AND src='glossary/note'", (bundle,))}
    assert "people" not in targets
    assert "team folder" not in out["body"] and "team index" not in out["body"]


def test_read_calls_do_not_hold_the_write_lock(reference_bundle, roles):
    import sqlite3
    import threading

    bundle, own = reference_bundle, roles["own"]
    service.open_concept(own, bundle, "glossary/guide")  # build the index
    result = {}
    original = service._redacted

    def probe(*args, **kwargs):
        # While a read call is in progress, another connection must be able to write.
        other = sqlite3.connect(str(connect().execute("PRAGMA database_list").fetchone()[2]), timeout=0)
        try:
            other.execute("BEGIN IMMEDIATE")
            other.execute("ROLLBACK")
            result["writable"] = True
        except sqlite3.OperationalError:
            result["writable"] = False
        finally:
            other.close()
        return original(*args, **kwargs)

    service._redacted = probe
    try:
        t = threading.Thread(target=service.open_concept, args=(own, bundle, "glossary/guide"))
        t.start()
        t.join(10)
    finally:
        service._redacted = original
    assert result == {"writable": True}
    rows = connect().execute(
        "SELECT COUNT(*) FROM access_log WHERE persona=? AND tool='open_concept'", (own,)).fetchone()[0]
    assert rows == 2
