from dataclasses import dataclass
import json
from pathlib import Path
import tempfile

from palettes import DEFAULT_PALETTE, PALETTES


PALETTE_RENAMES = {"Cyber": "Cyberpop", "Dark Fantasy": "Dark Crimson"}


@dataclass(frozen=True)
class Options:
    palette: str = DEFAULT_PALETTE
    auto_update: bool = False
    open_download: bool = False


def load_options(path):
    try:
        values = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return Options()
    if not isinstance(values, dict):
        return Options()
    palette = values.get("palette")
    if isinstance(palette, str):
        palette = PALETTE_RENAMES.get(palette, palette)
    if not isinstance(palette, str) or palette not in PALETTES:
        palette = DEFAULT_PALETTE
    return Options(palette, values.get("auto_update") is True, values.get("open_download") is True)


def write_setting(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as pending:
            temporary = Path(pending.name)
            pending.write(value)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
