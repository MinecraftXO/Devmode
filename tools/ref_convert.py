# -*- coding: utf-8 -*-
"""用参考实现（qwertycxz/ADOFAI-2PlanetsTo3Planets）转换指定谱面，输出统计并落盘。"""
import importlib.util
import json
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(os.path.dirname(HERE), ".workbuddy", "ref", "refcore.py")


def load_ref():
    spec = importlib.util.spec_from_file_location("refcore", REF)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def norm(delta):
    d = delta % 360.0
    if d > 180.0:
        d -= 360.0
    return round(d, 3)


def stats(d):
    a = [float(x) for x in (d.get("angleData") or [])]
    turns = []
    for i in range(1, len(a)):
        if a[i] == 999 or a[i - 1] == 999:
            continue
        turns.append(norm(a[i] - a[i - 1]))
    acts = d.get("actions") or []
    tw = [x.get("floor") for x in acts if x.get("eventType") == "Twirl"]
    mp = [(x.get("floor"), x.get("planets")) for x in acts if x.get("eventType") == "MultiPlanet"]
    ss = [(x.get("floor"), x.get("speedType"), round(x.get("bpmMultiplier", 0), 4), round(x.get("beatsPerMinute", 0), 3))
          for x in acts if x.get("eventType") == "SetSpeed"]
    hv = [(x.get("floor"), x.get("duration")) for x in acts if x.get("eventType") == "Hold"]
    return {"n": len(a), "mid": sum(1 for x in a if x == 999),
            "turns": dict(Counter(turns)), "twirls": tw, "mp": mp, "ss": ss, "hold": hv,
            "actions": len(acts)}


def main():
    src = sys.argv[1]
    out = sys.argv[2]
    ref = load_ref()
    with open(src, "r", encoding="utf-8-sig") as fh:
        main = json.load(fh)
    lv = ref.Level(main)
    lv.loadLevelFromMain()
    print("原始 length=%d ; planets=%d 项" % (lv.length, len(lv.planets)))
    lv.setPlanets(1, lv.length, 3)
    lv.convertByPlanets()
    before = stats(json.loads(json.dumps(main)))
    ra = [float(x) for x in lv.main["angleData"]]
    print("参考输出 angleData 格数 = %d ; midspin = %d" % (len(ra), sum(1 for x in ra if x == 999)))
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(lv.main, fh, ensure_ascii=False)
    print("已写出：%s" % out)
    print("参考输出统计：")
    print(json.dumps(stats(lv.main), ensure_ascii=False, sort_keys=True, indent=1))
    print("参考输出 前 30 格角度：%s" % ra[:30])


if __name__ == "__main__":
    main()
