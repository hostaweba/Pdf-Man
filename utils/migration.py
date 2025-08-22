import os
import json
import datetime
from utils.thumbnail_helpers import thumbnail_path_for, page_count

# ---------------------------
# Migration: support older json formats
# ---------------------------
def migrate_old_file_to_new(path: str) -> dict:
    """
    If the data file is in old format (flat list of pdf objects or paths),
    convert to the new grouped structure:
    { "groups": {"Default": [ ... ] }, "active_group": "Default" }
    """
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
    except Exception:
        return {"groups": {"Default": []}, "active_group": "Default"}
    # If already has groups -> return as is
    if isinstance(raw, dict) and "groups" in raw:
        return raw
    # If it's a list:
    if isinstance(raw, list):
        new = {"groups": {"Default": []}, "active_group": "Default"}
        for entry in raw:
            # entry can be string path or dict with name/path
            if isinstance(entry, str):
                p = entry
                if os.path.exists(p):
                    new["groups"]["Default"].append({
                        "name": os.path.basename(p),
                        "path": os.path.abspath(p),
                        "thumbnail": thumbnail_path_for(p),
                        "pages": page_count(p),
                        "tags": [],
                        "date_added": datetime.datetime.now().isoformat()
                    })
            elif isinstance(entry, dict):
                p = entry.get("path") or entry.get("file") or ""
                if p and os.path.exists(p):
                    item = {
                        "name": entry.get("name", os.path.basename(p)),
                        "path": os.path.abspath(p),
                        "thumbnail": entry.get("thumbnail", thumbnail_path_for(p)),
                        "pages": entry.get("pages", page_count(p)),
                        "tags": entry.get("tags", []),
                        "date_added": entry.get("date_added", datetime.datetime.now().isoformat())
                    }
                    new["groups"]["Default"].append(item)
        return new
    # Unknown type -> fallback
    return {"groups": {"Default": []}, "active_group": "Default"}
