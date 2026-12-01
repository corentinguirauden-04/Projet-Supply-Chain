from __future__ import annotations

import ast
from pathlib import Path

try:
    import yaml as _yaml
except ImportError:
    _yaml = None


def _parse_scalar(val: str):
    val = val.strip()
    if val in {"", "null", "None", "~"}:
        return None
    if val.lower() == "true":
        return True
    if val.lower() == "false":
        return False
    if val.startswith("[") and val.endswith("]"):
        items = [x.strip() for x in val[1:-1].split(",") if x.strip()]
        return [_parse_scalar(x) for x in items]
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        return val[1:-1]
    try:
        return int(val)
    except ValueError:
        try:
            return float(val)
        except ValueError:
            return val


def _minimal_yaml_load(text: str) -> dict:
    """Lecteur YAML minimaliste à 2 niveaux (fallback stdlib si PyYAML est absent)."""
    root: dict = {}
    current_section: dict | None = None
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        key, _, rest = line.strip().partition(":")
        key = key.strip()
        rest = rest.strip()
        if indent == 0:
            if rest == "":
                current_section = {}
                root[key] = current_section
            else:
                current_section = None
                root[key] = _parse_scalar(rest)
        elif current_section is not None:
            current_section[key] = _parse_scalar(rest)
    return root


def load_config(path: str | Path = "config/settings.yaml") -> dict:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Configuration introuvable : {path}")
    text = path.read_text(encoding="utf-8")
    cfg = (_yaml.safe_load(text) if _yaml is not None else _minimal_yaml_load(text)) or {}
    cfg["_root"] = str(path.resolve().parent.parent)
    return cfg


def project_path(cfg: dict, relative_path: str) -> Path:
    return Path(cfg["_root"]) / relative_path

