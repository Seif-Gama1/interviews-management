"""Runtime settings. `config.json` sits next to main.py; env var UNIT_DB_PATH overrides the DB location."""
import json
import os
from pathlib import Path

DEFAULTS = {
    "db_path": "data/unit_data.xlsx",   # relative to the project folder, or an absolute / UNC path
    "backup_keep": 14,                  # daily backups kept in <db folder>/backups
}


def load(root: Path) -> dict:
    cfg = dict(DEFAULTS)
    f = root / "config.json"
    if f.exists():
        try:
            cfg.update(json.loads(f.read_text("utf-8")))
        except (OSError, ValueError):
            pass
    else:
        try:
            f.write_text(json.dumps(DEFAULTS, indent=2), "utf-8")
        except OSError:
            pass
    if os.environ.get("UNIT_DB_PATH"):
        cfg["db_path"] = os.environ["UNIT_DB_PATH"]
    p = Path(str(cfg["db_path"])).expanduser()
    cfg["db_path"] = p if p.is_absolute() else root / p
    return cfg
