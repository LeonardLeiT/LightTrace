"""Persist public workspace configuration separately from credentials."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from public.config.model_config import WorkspaceConfig
from public.config.providers import load_provider_definitions
from public.config.paths import DATA

DATABASE = DATA / "lighttrace.db"


def load_config(
    *,
    database: Path = DATABASE,
) -> WorkspaceConfig:
    """Read persisted settings, creating storage on first use.

    Args:
        database (Path): SQLite database path.

    Returns:
        WorkspaceConfig: Validated settings or first-run defaults.
    """
    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("CREATE TABLE IF NOT EXISTS config (id INTEGER PRIMARY KEY, value TEXT NOT NULL)")
        row = connection.execute("SELECT value FROM config WHERE id = 1").fetchone()
    if not row:
        return WorkspaceConfig()
    data = json.loads(row[0])
    definitions = load_provider_definitions()
    for provider in data.get("providers", []):
        definition = definitions.get(provider["id"])
        if definition:
            provider.update(name=definition.name, url=definition.url, protocol=definition.protocol,
                            reasoning_style=definition.reasoning_style)
            provider.setdefault("host", definition.host)
    return WorkspaceConfig.model_validate(data)


def save_config(
    config: WorkspaceConfig,
    *,
    database: Path = DATABASE,
) -> None:
    """Save validated public configuration atomically.

    Args:
        config (WorkspaceConfig): Public settings without secrets.
        database (Path): SQLite database path.

    Returns:
        None: Settings are committed.
    """
    definitions = load_provider_definitions()
    data = config.model_dump()
    for provider in data["providers"]:
        definition = definitions.get(provider["id"])
        if definition:
            for field in ("name", "url", "protocol"):
                del provider[field]
            if provider["host"] == definition.host:
                del provider["host"]
            if provider["reasoning_style"] == definition.reasoning_style:
                del provider["reasoning_style"]
    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("CREATE TABLE IF NOT EXISTS config (id INTEGER PRIMARY KEY, value TEXT NOT NULL)")
        connection.execute("INSERT OR REPLACE INTO config (id, value) VALUES (1, ?)", (json.dumps(data),))
