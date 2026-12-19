# -*- coding: utf-8 -*-
"""Identify recent conversion exports + Worlds products so the right pair can be audited."""
import json, os, collections

EXPORTS = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports"
WORLDS  = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
GAMEDIR = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
OUT = r"C:\Users\miden\AppData\Local\Temp\diag_now.txt"


def load(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception as e:
        return {"__err__": str(e)}


def info(path):
    d = load(path)
    if "__err__" in d:
        return "UNREADABLE: " + d["__err__"]
    s = d.get("settings") or {}
    acts = d.get("actions") or []
    cnt = collections.Counter()
    for a in acts:
        if isinstance(a, dict):
            cnt[a.get("eventType")] += 1
    ang = d.get("angleData") or []
    deco = d.get("decorations") or {}
    return ("floors=%-5d bpm=%-7s song=%-42s artist=%-18s author=%-14s "
            "events=%-5d deco=%-4d MoveDeco=%-4d SetSpeed=%-3d MultiPlanet=%-3d Twirl=%-4d Pause=%d"
            % (len(ang), s.get("bpm"), str(s.get("song"))[:42], str(s.get("artist"))[:18],
               str(s.get("author"))[:14], len(acts), len(deco), cnt.get("MoveDecorations", 0),
               cnt.get("SetSpeed", 0), cnt.get("MultiPlanet", 0), cnt.get("Twirl", 0),
               cnt.get("Pause", 0)))


def main():
    L = []
    names = [n for n in os.listdir(EXPORTS) if n.endswith(".adofai") and n.startswith("planets_")]
    orig = sorted(n for n in names if n.startswith("planets_original_"))
    conv = sorted(n for n in names if n.startswith("planets_from2to3_"))
    by_key = collections.defaultdict(list)
    for c in conv:
        by_key[c[len("planets_from2to3_"):-len(".adofai")][:15]].append(c)

    L.append("=== exports: last 10 conversion pairs (newest last) ===")
    pairs = []
    for o in orig:
        key = o[len("planets_original_"):-len(".adofai")][:15]
        cs = by_key.get(key) or []
        pairs.append((key, o, cs[0] if cs else None))
    for key, o, c in pairs[-10:]:
        L.append("")
        L.append("-- %s" % key)
        L.append("   SRC %-52s %s" % (o, info(os.path.join(EXPORTS, o))))
        if c:
            L.append("   PRD %-52s %s" % (c, info(os.path.join(EXPORTS, c))))
        else:
            L.append("   PRD (none)")

    L.append("")
    L.append("=== Worlds\\ subdirs with main.adofai ===")
    for d in sorted(os.listdir(WORLDS)):
        p = os.path.join(WORLDS, d, "main.adofai")
        if os.path.exists(p):
            L.append("   %-46s %s" % (d, info(p)))
        else:
            try:
                n = len(os.listdir(os.path.join(WORLDS, d)))
            except Exception:
                n = -1
            L.append("   %-46s (no main.adofai, files=%d)" % (d, n))

    L.append("")
    L.append("=== game root: bare official level files ===")
    try:
        for n in sorted(os.listdir(GAMEDIR)):
            fp = os.path.join(GAMEDIR, n)
            if os.path.isfile(fp) and "." not in n:
                L.append("   %-24s %d B" % (n, os.path.getsize(fp)))
    except Exception as e:
        L.append("   ERR " + str(e))

    L.append("")
    L.append("=== Player.log version line ===")
    for lg in [os.path.join(os.environ.get("USERPROFILE", ""), "AppData", "LocalLow", "7th Beat Games",
                            "A Dance of Fire and Ice", "Player.log")]:
        if os.path.exists(lg):
            try:
                with open(lg, encoding="utf-8", errors="replace") as f:
                    for i, line in enumerate(f):
                        if i > 40:
                            break
                        if "Version" in line or "devmode" in line.lower():
                            L.append("   L%d %s" % (i + 1, line.rstrip()[:160]))
            except Exception as e:
                L.append("   ERR " + str(e))
        else:
            L.append("   not found: " + lg)

    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(L))
    print("wrote", OUT, len(L))


if __name__ == "__main__":
    main()
