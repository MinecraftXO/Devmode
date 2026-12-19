"""Check decoration `visible` flags inside as-shipped level zips.

Zips are never touched by the game editor, so their level files show what the
AUTHORS actually shipped. If most decorations are `visible:false` there too,
then "hidden at start" is normal authored content, not an export bug.

Usage:
  python tools/zip_deco_stats.py <zip1> [zip2 ...]
"""

import io
import json
import sys
import zipfile
from collections import Counter


def stat(raw):
    data = json.loads(raw.decode("utf-8-sig"))
    decos = data.get("decorations") or []
    states = Counter("missing" if "visible" not in d else str(d["visible"]).lower() for d in decos)
    actions = data.get("actions") or []
    deco_events = Counter()
    for a in actions:
        if isinstance(a, dict) and str(a.get("eventType", "")).startswith("MoveDecoration"):
            deco_events["on" if a.get("visible") is True else "off" if a.get("visible") is False else "other"] += 1
    settings = data.get("settings") or {}
    return {
        "floors": len(data.get("angleData") or []) or (len(str(data.get("pathData") or "")) and str(data.get("pathData")).count(",") + 1),
        "song": settings.get("song"),
        "decos": len(decos),
        "states": dict(states),
        "move_deco": dict(deco_events),
    }


for zip_path in sys.argv[1:]:
    print("=" * 70)
    print("ZIP", zip_path)
    try:
        with zipfile.ZipFile(zip_path) as zf:
            names = [n for n in zf.namelist() if n.lower().endswith(".adofai")]
            if not names:
                print("  (no .adofai inside)")
            for name in names[:12]:
                try:
                    info = stat(zf.read(name))
                    print("  %-52s floors=%-5s decos=%-4s %s move=%s song=%r"
                          % (name.split("/")[-1][:52], info["floors"], info["decos"],
                             info["states"], info["move_deco"], info["song"]))
                except Exception as exc:  # noqa: BLE001
                    print("  %-52s ! %s" % (name.split("/")[-1][:52], exc))
            if len(names) > 12:
                print("  ... %d more .adofai files" % (len(names) - 12))
    except Exception as exc:  # noqa: BLE001
        print("  cannot open:", exc)
