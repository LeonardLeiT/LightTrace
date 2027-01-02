"""Expose the public agent registry."""

import json

from fastapi import APIRouter

from public.config.paths import WORKSPACE

router = APIRouter()


def load_agents() -> list[dict]:
    """Read the public agent cards from the workspace registry.

    Returns:
        list[dict]: Agent names, descriptions, icons and status.
    """
    registry = json.loads((WORKSPACE / "registry" / "agents.json").read_text(encoding="utf-8"))
    fields = ("id", "name", "description", "status", "icon", "keywords", "workflows")
    return [{key: agent[key] for key in fields if key in agent} for agent in registry["agents"]]


def agent_ids() -> set[str]:
    """Read the IDs of every registered agent.

    Returns:
        set[str]: Agent IDs from the workspace registry.
    """
    return {agent["id"] for agent in load_agents()}


@router.get("/api/agents")
def list_agents() -> list[dict]:
    """Read the public agent cards for the agent square.

    Returns:
        list[dict]: Agent names, descriptions, icons and status.
    """
    return load_agents()
