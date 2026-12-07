"""Set up and start n8n on your computer (phase 8).

    uv run scripts/n8n.py setup     once, and again after changing .env or n8n/*.json
    uv run scripts/n8n.py start     every time you want the workflows running

setup
  1. Adds INTAKE_API_KEY and APPROVAL_LINK_SECRET to .env if they're missing
     (long random values; the API and n8n share the first one).
  2. Gives n8n two credentials made from .env: the intake key (sent as the
     X-Intake-Key header) and your email login (SMTP_*).
  3. Imports the two workflows in n8n/ and publishes them, so the form and
     the 7 AM schedule work without opening the editor.

start
  Runs n8n at http://localhost:5678 (Ctrl+C stops it). The first time, the
  browser asks you to create an n8n owner login; it stays on your computer.

n8n itself is downloaded by npx the first time (a few minutes) and needs
Node.js 24 or newer. n8n keeps its data in your home folder (.n8n).
Re-running setup replaces the two workflows with the files in n8n/, so
make lasting changes in those files (or export them back from n8n).
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env"
WORKFLOWS = ROOT / "n8n"
N8N_VERSION = "2.49.9"
INTAKE_CREDENTIAL_ID = "PropOpsIntakeKey1"
SMTP_CREDENTIAL_ID = "PropOpsSmtpEmail01"
WORKFLOW_IDS = ["PropOpsTenantIntake", "PropOpsMorningDigest"]


def env() -> dict[str, str]:
    values = {k: (v or "").strip() for k, v in dotenv_values(ENV_FILE).items()}
    return {**values, **{k: v for k, v in os.environ.items() if k in values and v}}


def add_secret_if_missing(name: str) -> None:
    if env().get(name):
        return
    with ENV_FILE.open("a", encoding="utf-8") as f:
        f.write(f"\n{name}={secrets.token_urlsafe(32)}\n")
    print(f"Added {name} to .env")


def npx() -> str:
    found = shutil.which("npx.cmd") or shutil.which("npx")
    if not found:
        sys.exit("npx not found. Install Node.js 24 (see docs/work-orders.md, step 1).")
    return found


def node_major() -> int:
    node = shutil.which("node")
    if not node:
        return 0
    out = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip()
    return int(out.lstrip("v").split(".")[0] or 0)


def n8n(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    cmd = [npx(), "--yes", f"n8n@{N8N_VERSION}", *args]
    run_env = {**os.environ, "GENERIC_TIMEZONE": "America/Chicago", "N8N_DIAGNOSTICS_ENABLED": "false"}
    result = subprocess.run(cmd, env=run_env, text=True, capture_output=True)
    if check and result.returncode != 0:
        print(result.stdout[-2000:], result.stderr[-2000:], sep="\n")
        sys.exit(f"n8n {args[0]} failed (above).")
    return result


def setup() -> None:
    if not ENV_FILE.exists():
        sys.exit("No .env file. Copy .env.example to .env first.")
    if node_major() < 24:
        sys.exit("n8n needs Node.js 24 or newer. Check with: node --version  (docs/work-orders.md, step 1)")
    add_secret_if_missing("INTAKE_API_KEY")
    add_secret_if_missing("APPROVAL_LINK_SECRET")
    values = env()
    missing = [n for n in ("APPROVER_EMAIL", "SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD")
               if not values.get(n)]
    if missing:
        sys.exit(f"Add these to .env first: {', '.join(missing)}  (docs/work-orders.md, step 2)")

    port = int(values["SMTP_PORT"])
    credentials = [
        {
            "id": INTAKE_CREDENTIAL_ID,
            "name": "Property ops intake key",
            "type": "httpHeaderAuth",
            "data": {"name": "X-Intake-Key", "value": values["INTAKE_API_KEY"]},
        },
        {
            "id": SMTP_CREDENTIAL_ID,
            "name": "Property ops email (SMTP)",
            "type": "smtp",
            "data": {
                "user": values["SMTP_USER"],
                "password": values["SMTP_PASSWORD"],
                "host": values["SMTP_HOST"],
                "port": port,
                # 465 = SSL from the start; 587 and 25 upgrade with STARTTLS.
                "secure": port == 465,
                "disableStartTls": values.get("SMTP_STARTTLS", "true").lower() == "false",
            },
        },
    ]
    api_url = values.get("WEB_API_URL") or "http://localhost:8000"
    # The credentials file holds your email password, so it only exists for
    # the few seconds the import takes.
    with tempfile.TemporaryDirectory(prefix="n8n-setup-") as tmp:
        cred_file = Path(tmp) / "credentials.json"
        cred_file.write_text(json.dumps(credentials), encoding="utf-8")
        print("Importing credentials (the first run downloads n8n: a few minutes)...")
        n8n("import:credentials", f"--input={cred_file}")
        for path in sorted(WORKFLOWS.glob("*.json")):
            workflow = json.loads(path.read_text(encoding="utf-8"))
            text = json.dumps(workflow).replace("http://localhost:8000", api_url.rstrip("/"))
            copy = Path(tmp) / path.name
            copy.write_text(text, encoding="utf-8")
            print(f"Importing workflow: {workflow['name']}")
            n8n("import:workflow", f"--input={copy}")
    for workflow_id in WORKFLOW_IDS:
        n8n("publish:workflow", f"--id={workflow_id}")
    print("\nDone. Start n8n with:  uv run scripts/n8n.py start")
    print("Restart the API too, so it reads the new keys in .env.")


def start() -> None:
    if node_major() < 24:
        sys.exit("n8n needs Node.js 24 or newer. Check with: node --version")
    print("n8n is starting at http://localhost:5678  (Ctrl+C to stop)")
    print("Tenant form: http://localhost:5678/form/maintenance-request")
    run_env = {
        "GENERIC_TIMEZONE": "America/Chicago",
        "N8N_DIAGNOSTICS_ENABLED": "false",
        # Only this computer can open n8n and the tenant form.
        "N8N_LISTEN_ADDRESS": "127.0.0.1",
        **os.environ,
    }
    try:
        subprocess.run([npx(), "--yes", f"n8n@{N8N_VERSION}", "start"], env=run_env)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "setup":
        setup()
    elif command == "start":
        start()
    else:
        sys.exit(__doc__)
