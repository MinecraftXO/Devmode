"""Inspect ADOFAI level files for decoration visibility problems.

Usage:
  python tools/inspect_decorations.py [root]

Walks every *.adofai under root (default: Documents\\A Dance of Fire and Ice\\Worlds)
and reports, per file:
  - floor count (pathData / angleData length)
  - decoration count, how many visible=true / false, how many have no "visible" key
  - for hidden ones: a few samples {floor, tag, image, depth, opacity, color}
  - decoration tag histogram (top 8)
Always read-only; never writes to the level files.
"""

import json
import os
import sys
from collections import Counter

DEFAULT_ROOT = os.path.join(
    os.path.expanduser("~"), "Documents", "A Dance of Fire and Ice", "Worlds"
)


def load(path):
    with open(path, "r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def floor_count(data):
    angle = data.get("angleData")
    if isinstance(angle, list) and angle:
        return len(angle)
    path = data.get("pathData")
    if isinstance(path, str):
        return len([c for c in path if c != ","])
    return 0


def describe(path):
    try:
        data = load(path)
    except Exception as exc:  # noqa: BLE001
        return ["  ! parse failed: %s" % exc]

    decos = data.get("decorations")
    lines = []
    lines.append(
        "  floors=%d  decorations=%s" % (floor_count(data), len(decos) if isinstance(decos, list) else "none")
    )
    if not isinstance(decos, list) or not decos:
        return lines

    vis_true = vis_false = vis_missing = 0
    tags = Counter()
    hidden_samples = []
    hidden_images = Counter()
    for deco in decos:
        if not isinstance(deco, dict):
            continue
        tag = deco.get("tag")
        if tag is not None:
            tags[str(tag)] += 1
        if "visible" in deco:
            if deco["visible"] is True:
                vis_true += 1
            else:
                vis_false += 1
                hidden_images[str(deco.get("decorationImage"))] += 1
                if len(hidden_samples) < 6:
                    hidden_samples.append(
                        "      floor=%s tag=%s image=%s depth=%s opacity=%s color=%s"
                        % (
                            deco.get("floor"),
                            deco.get("tag"),
                            deco.get("decorationImage"),
                            deco.get("depth"),
                            deco.get("opacity"),
                            deco.get("color"),
                        )
                    )
        else:
            vis_missing += 1

    lines.append(
        "  visible: true=%d false=%d missing-key=%d" % (vis_true, vis_false, vis_missing)
    )
    if tags:
        lines.append("  tag histogram: " + ", ".join("%s x%d" % kv for kv in tags.most_common(8)))
    if vis_false:
        lines.append("  hidden image histogram: " + ", ".join("%s x%d" % kv for kv in hidden_images.most_common(6)))
        lines.extend(hidden_samples)

    actions = data.get("actions")
    if isinstance(actions, list):
        types = Counter(str(a.get("eventType")) for a in actions if isinstance(a, dict))
        lines.append("  actions=%d %s" % (len(actions), dict(types.most_common(6))))
    return lines


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_ROOT
    print("ROOT=%s" % root)
    if not os.path.isdir(root):
        print("  root missing")
        return
    for name in sorted(os.listdir(root)):
        folder = os.path.join(root, name)
        if not os.path.isdir(folder):
            continue
        for entry in sorted(os.listdir(folder)):
            if not entry.lower().endswith(".adofai"):
                continue
            path = os.path.join(folder, entry)
            stat = os.stat(path)
            print("\n%s\\%s  (%d bytes, %s)" % (name, entry, stat.st_size, __import__("time").strftime("%Y-%m-%d %H:%M", __import__("time").localtime(stat.st_mtime))))
            for line in describe(path):
                print(line)


if __name__ == "__main__":
    main()
