"""Generate and launch an OpenCode workspace for a registered persona."""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import policy
from .config import CONFIG_DIR, SOLUTION_DIR, WORKSPACES_DIR, bundles_yaml, db_path


def workspace_path(persona: dict) -> Path:
    name = persona["workspace"]
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name):
        raise ValueError(f"Invalid workspace for persona {persona['id']}.")
    root = WORKSPACES_DIR.resolve()
    workspace = root / name
    if workspace.resolve() != workspace:
        raise ValueError(f"Workspace points to another location: {workspace}")
    return workspace


def make_workspace(persona_id: str) -> Path:
    persona = policy.get_persona(persona_id)
    if persona is None:
        raise ValueError(f"Unknown persona: {persona_id}")
    workspace = workspace_path(persona)
    template = WORKSPACES_DIR / "_template"
    config = json.loads((template / "opencode.json").read_text(encoding="utf-8"))
    server = config["mcp"]["servers"]["pi"]
    server["command"] = [sys.executable, str(SOLUTION_DIR / "server" / "mcp_server.py")]
    server["environment"] = {
        "PI_WORKSPACE": persona_id,
        "PI_DB": str(db_path().resolve()),
        "PI_CONFIG_DIR": str(CONFIG_DIR.resolve()),
        "PI_BUNDLES_YAML": str(bundles_yaml().resolve()),
    }

    workspace.mkdir(exist_ok=True)
    for subdir in ("input", "output", ".opencode"):
        directory = workspace / subdir
        if directory.resolve() != directory:
            raise ValueError(f"Workspace directory points to another location: {directory}")
        directory.mkdir(exist_ok=True)
        if any(path.resolve() != path for path in directory.rglob("*")):
            raise ValueError(f"Workspace directory contains a link to another location: {directory}")
    skills = template / ".opencode" / "skills"
    if skills.is_dir():
        target = workspace / ".opencode" / "skills"
        if target.resolve() != target:
            raise ValueError(f"Workspace skills point to another location: {target}")
        shutil.copytree(skills, target, dirs_exist_ok=True)

    # Replace the directory entry atomically, including if a previous config was a symlink.
    config_file = workspace / "opencode.json"
    with NamedTemporaryFile("w", dir=workspace, encoding="utf-8", delete=False) as temp:
        json.dump(config, temp, indent=2)
        temp.write("\n")
    Path(temp.name).replace(config_file)
    return workspace


def launch_workspace(workspace: Path) -> int:
    executable, env = opencode_runtime(workspace)
    return subprocess.call([executable, "--standalone", str(workspace)], cwd=workspace, env=env)


def _load_dotenv(env: dict) -> None:
    """Fill missing variables from solution/.env (e.g. OPENROUTER_API_KEY) without overriding."""
    dotenv = SOLUTION_DIR / ".env"
    if not dotenv.is_file():
        return
    for line in dotenv.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and key and not key.startswith("#") and not env.get(key):
            env[key] = value.strip().strip('"').strip("'")


def start_run(workspace: Path, message: str, model: str) -> subprocess.Popen:
    """Start a headless OpenCode run in the persona workspace; output goes to <workspace>/run.log."""
    executable, env = opencode_runtime(workspace)
    log_file = open(workspace / "run.log", "w", encoding="utf-8")
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    return subprocess.Popen(
        [executable, "run", "--standalone", "--auto", "-m", model, "--title", "ui-run", message],
        cwd=workspace, env=env, stdout=log_file, stderr=subprocess.STDOUT, creationflags=flags)


def opencode_runtime(workspace: Path) -> tuple[str, dict]:
    executable = shutil.which("opencode") or shutil.which("opencode2")
    if not executable:
        name = "opencode.exe" if os.name == "nt" else "opencode"
        local_executable = Path(sys.prefix) / "opencode-2.2.7" / name
        if not local_executable.is_file():
            raise ValueError(f"Install OpenCode 2.2.7 on PATH or place it at {local_executable}.")
        executable = str(local_executable)
    runtime = workspace / ".opencode-runtime"
    if runtime.resolve() != runtime:
        raise ValueError(f"Workspace runtime points to another location: {runtime}")
    env = os.environ.copy()
    for name in ("CONFIG", "DATA", "STATE", "CACHE"):
        env[f"XDG_{name}_HOME"] = str(runtime / name.lower())
    env["OPENCODE_DB"] = str(runtime / "session.db")
    _load_dotenv(env)
    return executable, env
