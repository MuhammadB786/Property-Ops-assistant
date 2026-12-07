"""Connect this project's MCP server to Claude Desktop.

    uv run scripts/install_claude_desktop.py          add (or update) the server
    uv run scripts/install_claude_desktop.py --show   only print what it would write

Adds a "property-ops" entry to Claude Desktop's claude_desktop_config.json,
keeping every other setting and server in the file, and saves a backup
first (claude_desktop_config.json.bak). Run it again after moving the repo
folder. Then fully quit Claude Desktop (system tray icon > Quit, not just
closing the window) and open it again.

Where the file lives:
  Windows  %APPDATA%\\Claude\\claude_desktop_config.json
           Claude Desktop installed from the Microsoft Store or the newer
           installer (MSIX) may read a private copy instead:
           %LOCALAPPDATA%\\Packages\\Claude_<id>\\LocalCache\\Roaming\\Claude\\
           Newer versions use %LOCALAPPDATA%\\Claude-Data\\claude_<id>\\.
           This script writes the entry to every one of these that exists.
           To check which file the app reads: Settings > Desktop app >
           Extensions > Manage > Local MCP servers > Edit config.
  macOS    ~/Library/Application Support/Claude/claude_desktop_config.json

The entry starts mcp_server/server.py with this project's own Python
(.venv), so Claude Desktop doesn't depend on PATH or on uv.
"""

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SERVER = ROOT / "mcp_server" / "server.py"
NAME = "property-ops"


def config_files() -> list[Path]:
    if sys.platform == "win32":
        paths = [Path(os.environ["APPDATA"]) / "Claude" / "claude_desktop_config.json"]
        local = Path(os.environ.get("LOCALAPPDATA", ""))
        packages = local / "Packages"
        if packages.is_dir():
            for pkg in sorted(packages.glob("Claude_*")):
                paths.append(pkg / "LocalCache" / "Roaming" / "Claude" / "claude_desktop_config.json")
        # Newer versions (late 2026) keep their data in Claude-Data\claude_<id>\.
        data = local / "Claude-Data"
        if data.is_dir():
            for folder in sorted(data.glob("claude_*")):
                if folder.is_dir():
                    paths.append(folder / "claude_desktop_config.json")
        return paths
    if sys.platform == "darwin":
        return [Path.home() / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"]
    return [Path.home() / ".config" / "Claude" / "claude_desktop_config.json"]


def python_path() -> Path:
    venv = ROOT / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if not venv.exists():
        sys.exit("No .venv in the repo yet. Run `uv sync` first, then this script again.")
    return venv


def model_cached() -> bool:
    try:
        from huggingface_hub import try_to_load_from_cache

        return isinstance(try_to_load_from_cache("thenlper/gte-small", "config.json"), str)
    except Exception:
        return False


def entry() -> dict:
    env = {"PYTHONIOENCODING": "utf-8"}
    if model_cached():
        # The model is already on disk: don't ask Hugging Face for updates
        # every time Claude Desktop starts (faster, works offline).
        env["HF_HUB_OFFLINE"] = "1"
    return {"command": str(python_path()), "args": [str(SERVER)], "env": env}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--show", action="store_true", help="print the entry and the files, change nothing")
    args = parser.parse_args()

    server = entry()
    print(f'"{NAME}": ' + json.dumps(server, indent=2) + "\n")
    targets = config_files()
    if args.show:
        print("Would write to:\n  " + "\n  ".join(str(p) for p in targets))
        return

    for path in targets:
        config = {}
        if path.exists():
            text = path.read_text(encoding="utf-8").strip()
            if text:
                try:
                    config = json.loads(text)
                except json.JSONDecodeError as exc:
                    sys.exit(f"{path} isn't valid JSON ({exc}). Fix or delete it, then run this again.")
            shutil.copy2(path, path.with_name(path.name + ".bak"))
        path.parent.mkdir(parents=True, exist_ok=True)
        config.setdefault("mcpServers", {})[NAME] = server
        path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {path}")

    print("\nNow quit Claude Desktop completely (tray icon > Quit) and open it again.")
    print("In a new chat, the tools menu should list property-ops with 3 tools.")


if __name__ == "__main__":
    main()
