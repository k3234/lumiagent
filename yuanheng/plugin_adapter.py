"""Plugin adapter: only manifests that can answer four questions may register."""

from dataclasses import dataclass, field

MAX_TIMEOUT_S = 300
REQUIRED = ("id", "version", "triggers", "inputs", "outputs", "timeout_s")


@dataclass
class ToolSpec:
    """Normalised description of one external tool."""

    id: str
    version: str
    kind: str
    triggers: list = field(default_factory=list)
    inputs: dict = field(default_factory=dict)
    outputs: dict = field(default_factory=dict)
    timeout_s: int = 30


def infer_kind(triggers):
    """Maps trigger words to one of the four task kinds."""
    text = " ".join(triggers).lower()
    if any(word in text for word in ("表格", "排版", "格式", "table", "typeset")):
        return "typeset"
    if any(word in text for word in ("代码", "函数", "code", "script")):
        return "code"
    if any(word in text for word in ("计划", "步骤", "plan", "roadmap")):
        return "plan"
    return "generic"


def validate_manifest(manifest):
    """Returns (ok, missing): every required field must be present and sane."""
    if not isinstance(manifest, dict):
        return False, list(REQUIRED)
    missing = [key for key in REQUIRED if not manifest.get(key)]
    timeout = manifest.get("timeout_s")
    if timeout is not None and not (0 < int(timeout) <= MAX_TIMEOUT_S):
        missing.append("timeout_s_out_of_range")
    return (not missing), missing


def from_trae_plugin(raw, timeout_s=120):
    """Maps a Trae plugin.json into our manifest.

    Triggers come from keywords; inputs/outputs are declared defaults, so a mapped
    manifest is structurally valid but semantically weaker than a hand-written one.
    """
    if not isinstance(raw, dict) or not raw.get("name") or not raw.get("version"):
        raise ValueError("trae plugin needs name and version")
    triggers = [str(word) for word in (raw.get("keywords") or [])] or [str(raw["name"])]
    return {
        "id": str(raw["name"]),
        "version": str(raw["version"]),
        "triggers": triggers,
        "inputs": {"text": "string"},
        "outputs": {"text": "string"},
        "timeout_s": min(int(timeout_s), MAX_TIMEOUT_S),
    }


def from_manifest(manifest):
    """Builds a ToolSpec or raises ValueError listing what the manifest lacks."""
    ok, missing = validate_manifest(manifest)
    if not ok:
        raise ValueError(f"manifest rejected: {','.join(missing)}")
    triggers = list(manifest["triggers"])
    return ToolSpec(
        id=str(manifest["id"]),
        version=str(manifest["version"]),
        kind=infer_kind(triggers),
        triggers=triggers,
        inputs=dict(manifest["inputs"]),
        outputs=dict(manifest["outputs"]),
        timeout_s=int(manifest["timeout_s"]),
    )
