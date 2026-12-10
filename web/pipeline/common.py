"""Shared paths and helpers for the web site build (web/pipeline)."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
CACHE_DIR = ROOT / "cache"
RAW_VIDEO_DIR = CACHE_DIR / "raw"
DEBUG_DIR = CACHE_DIR / "debug"
LIBRARY_DIR = ROOT / "library"          # master clips: clean, cropped, silent, full quality
SITE_DIR = ROOT / "site"
SITE_VIDEO_DIR = SITE_DIR / "videos"     # web clips: small, loop-friendly
SITE_DATA_DIR = SITE_DIR / "data"

CATALOG_PATH = DATA_DIR / "crossfit_movements.json"
CLIPS_PATH = DATA_DIR / "clips.json"

# Location of the crawler repo (local checkout). Overridable for CI.
CRAWLER_DIR = Path(os.environ.get("WOD_CRAWLER_DIR", ROOT.parent))

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/142.0 Safari/537.36"
)


def read_json(path, default=None):
    path = Path(path)
    if not path.exists():
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_json(path, data, compact=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        if compact:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        else:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
