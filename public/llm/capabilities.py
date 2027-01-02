"""Normalize explicit capability metadata without guessing from model names."""


def describe_model(
    row: dict,
) -> dict:
    """Extract capabilities explicitly advertised by a provider.

    Args:
        row (dict): Raw model discovery record.

    Returns:
        dict: Model identifier, capability flags and metadata source.
    """
    capabilities = dict.fromkeys(["vision", "reasoning", "tools", "web", "embedding"])
    metadata = row.get("capabilities", {})
    if isinstance(metadata, dict):
        aliases = {"vision": ["vision"], "reasoning": ["reasoning", "thinking"], "tools": ["tools", "tool_calling", "function_calling"], "web": ["web", "web_search"], "embedding": ["embedding"]}
        for name, keys in aliases.items():
            for key in keys:
                if isinstance(metadata.get(key), bool):
                    capabilities[name] = metadata[key]
                    break
    architecture = row.get("architecture", {})
    if isinstance(architecture, dict) and isinstance(architecture.get("input_modalities"), list):
        capabilities["vision"] = "image" in architecture["input_modalities"]
    parameters = row.get("supported_parameters")
    if isinstance(parameters, list):
        capabilities["tools"] = "tools" in parameters
        if "reasoning" in parameters or "reasoning_effort" in parameters:
            capabilities["reasoning"] = True
    methods = row.get("supportedGenerationMethods")
    if isinstance(methods, list) and "embedContent" in methods:
        capabilities["embedding"] = True
    return {
        "id": str(row["id"]) if row.get("id") else str(row.get("name") or "").removeprefix("models/"),
        "capabilities": capabilities,
        "capability_source": "provider" if any(value is not None for value in capabilities.values()) else "unknown",
    }


def model_catalog(
    result: dict,
) -> dict:
    """Normalize model discovery for the workspace and agents.

    Args:
        result (dict): Raw provider discovery response.

    Returns:
        dict: Sorted model IDs and corresponding capability records.
    """
    rows = result.get("data", result.get("models", []))
    if not isinstance(rows, list):
        raise ValueError("Provider returned an invalid model list")
    details = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id") or row.get("name"), str):
            continue
        item = describe_model(row)
        if item["id"].strip():
            details[item["id"]] = item
    return {"models": sorted(details), "details": list(details.values())}
