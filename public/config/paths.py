"""Filesystem locations shared by the launcher and platform services."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKSPACE = ROOT / "workspace"
WEB_ROOT = WORKSPACE / "web"
DATA = ROOT / "data"
CHATS = DATA / "chats"
PROJECTS = DATA / "projects"
