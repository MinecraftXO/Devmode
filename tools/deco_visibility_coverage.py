"""Do MoveDecorations events ever reveal the decorations that start hidden?

For a level file (or several), counts how many `visible:false` decorations have a tag
that some MoveDecorations event turns ON (visible=true) or OFF (visible=false), and how
many are never touched by any visibility event.

Usage:
  python tools/deco_visibility_coverage.py <file.adofai> [more.adofai ...]
"""

import json
import os
import sys
from collections import Counter

SEP = set(" \t")


def tags_of(value):
    if not isinstance(value, str):
        return set()
    out = set()
    for token in value.replace("\t", " ").split(" "):
        token = token.strip()
        if token:
            out.add(token)
    return out


def analyze(path):
    with open(path, encoding="utf-8-sig") as handle:
        data = json.load(handle)

    decos = data.get("decorations") or []
    hidden = Counter()
    shown = Counter()
    for deco in decos:
        tag = str(deco.get("tag") or "")
        if "visible" in deco and deco["visible"] is False:
            hidden[tag] += 1
        else:
            shown[tag] += 1

    on_targets = Counter()
    off_targets = Counter()
    event_samples = []
    for action in data.get("actions") or []:
        if not isinstance(action, dict):
            continue
        if str(action.get("eventType")) not in ("MoveDecorations", "MoveDecoration"):
            continue
        if len(event_samples) < 3:
            event_samples.append({k: action.get(k) for k in ("floor", "tag", "eventTag", "visible", "opacity", "duration")})
        targets = tags_of(action.get("tag")) | tags_of(action.get("eventTag"))
        if action.get("visible") is True:
            for tag in targets:
                on_targets[tag] += 1
        elif action.get("visible") is False:
            for tag in targets:
                off_targets[tag] += 1

    hidden_total = sum(hidden.values())
    revealed = sum(count for tag, count in hidden.items() if tag in on_targets)
    revealed_after_off = sum(count for tag, count in hidden.items() if tag in on_targets and tag in off_targets)
    never = [(tag, count) for tag, count in hidden.items() if tag not in on_targets]
    never.sort(key=lambda kv: -kv[1])

    print("=" * 74)
    print(os.path.basename(path))
    print("  decorations=%d  start-hidden=%d  start-visible=%d" % (len(decos), hidden_total, sum(shown.values())))
    print("  MoveDecorations: distinct tags turned ON=%d, OFF=%d" % (len(on_targets), len(off_targets)))
    print("  hidden decorations whose tag is turned ON at some point: %d / %d (%.1f%%)"
          % (revealed, hidden_total, 100.0 * revealed / hidden_total if hidden_total else 0))
    if revealed_after_off:
        print("     of those, also turned OFF somewhere (base state genuinely hidden): %d" % revealed_after_off)
    print("  never turned ON (stay hidden unless a later-opacity event shows them): %d" % (hidden_total - revealed))
    if never:
        print("     biggest untouched hidden groups: " + ", ".join("%r x%d" % kv for kv in never[:8]))
    if event_samples:
        print("  sample MoveDecorations events:")
        for sample in event_samples:
            print("     ", json.dumps(sample, ensure_ascii=False))


for target in sys.argv[1:]:
    try:
        analyze(target)
    except Exception as exc:  # noqa: BLE001
        print("! %s: %s" % (target, exc))
