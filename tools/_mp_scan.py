# 临时分析：找出「带换球(MultiPlanet)事件的谱面」的换球模式与角度风格
import json, re, os, glob

FILES = []
for root in [r"D:\steam\steamapps\workshop\content\977950"]:
    for p in glob.glob(os.path.join(root, "*", "*.adofai")):
        try:
            raw = open(p, encoding="utf-8-sig", errors="replace").read()
        except Exception:
            continue
        if '"MultiPlanet"' in raw:
            FILES.append(p)

# 也看下关卡库里现成的三球成品有没有换球事件
for p in glob.glob(r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\*\main.adofai"):
    try:
        raw = open(p, encoding="utf-8-sig", errors="replace").read()
    except Exception:
        continue
    if '"MultiPlanet"' in raw:
        FILES.append(p)

for p in FILES:
    raw = open(p, encoding="utf-8-sig", errors="replace").read()
    txt = raw[raw.index("{"):]
    txt = re.sub(r",\s*([}\]])", r"\1", txt)
    try:
        data = json.loads(txt, strict=False)
    except Exception as e:
        print("=" * 70)
        print(p, "PARSE FAIL:", e)
        continue
    evs = [e for e in data.get("actions", []) if e.get("eventType") == "MultiPlanet"]
    mp = [(e.get("floor"), e.get("planets")) for e in evs]
    print("=" * 70)
    print(p)
    print("  angleData格数:", len(data.get("angleData", [])),
          " pathData:", "pathData" in data,
          " legacySpriteTiles:", data.get("legacySpriteTiles"),
          " version:", data.get("version"))
    print("  MultiPlanet:", mp)
    ad = data.get("angleData") or []
    if ad:
        non90 = sum(
            1 for i in range(1, len(ad))
            if ad[i] != 999 and ad[i - 1] != 999
            and abs((ad[i] - ad[i - 1]) % 90) > 1e-3
            and abs((ad[i] - ad[i - 1]) % 90 - 90) > 1e-3
        )
        print("  非90°倍数转角:", non90, "/", len(ad))
