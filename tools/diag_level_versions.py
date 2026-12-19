# -*- coding: utf-8 -*-
"""对比三球关卡 main.adofai 与各备份：格数 / 重合 / 缠绕 / 运镜(MoveCamera) / 事件总数 / 与 main 的角度差。"""
import io, json, os, sys

ROOT = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
sys.path.insert(0, os.path.join(ROOT, "tools"))
import untangle

NAMES = ["CI-X_三球", "CETX-X_三球", "CE-X_三球", "XS-X_三球", "CE-TX Dramatic Entrance!_三球"]


def load(p):
    with io.open(p, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def angles_of(d):
    return [float(v) for v in d.get("angleData", [])]


def cam_count(d):
    n = 0
    for a in d.get("actions", []) or []:
        if isinstance(a, dict) and a.get("eventType") == "MoveCamera":
            n += 1
    return n


def ev_count(d):
    return len(d.get("actions", []) or [])


def rot_count(d):
    """作者手工运镜里有 rotation 的数量（判断是不是真·作者运镜）。"""
    n = 0
    for a in d.get("actions", []) or []:
        if isinstance(a, dict) and a.get("eventType") == "MoveCamera" and "rotation" in a:
            n += 1
    return n


out = []
for name in NAMES:
    d = os.path.join(WORLDS, name)
    out.append("=" * 78)
    out.append("### " + name)
    if not os.path.isdir(d):
        out.append("  MISSING")
        continue
    files = ["main.adofai"] + sorted([f for f in os.listdir(d)
                                      if f.startswith("main.adofai.bak") or f == "backup.adofai"])
    main_ang = None
    rows = []
    for f in files:
        p = os.path.join(d, f)
        if not os.path.isfile(p):
            continue
        try:
            j = load(p)
        except Exception as e:
            rows.append((f, "LOAD-FAIL %s" % e, None))
            continue
        a = angles_of(j)
        if f == "main.adofai":
            main_ang = a
        m = untangle.metrics(a) if a else {"n": 0, "dup": 0, "tangle": 0, "density": 0.0}
        rows.append((f, "", {"n": m["n"], "dup": m["dup"], "tangle": m["tangle"],
                             "dens": m["density"], "cam": cam_count(j), "rot": rot_count(j),
                             "ev": ev_count(j), "ang": a,
                             "size": os.path.getsize(p),
                             "mt": os.path.getmtime(p)}))
    for f, err, r in rows:
        if r is None:
            out.append("  %-42s %s" % (f, err))
            continue
        diff = ""
        if main_ang is not None and r["ang"] is not None and f != "main.adofai":
            if len(r["ang"]) == len(main_ang):
                k = sum(1 for x, y in zip(r["ang"], main_ang) if abs(x - y) > 1e-6)
                diff = "  vs-main角度差=%d" % k
            else:
                diff = "  vs-main格数不同(%d)" % len(r["ang"])
        out.append("  %-42s n=%4d dup=%3d tangle=%3d dens=%5.2f%% MoveCamera=%3d(rot=%3d) 事件=%4d %8dB%s"
                   % (f, r["n"], r["dup"], r["tangle"], r["dens"], r["cam"], r["rot"], r["ev"], r["size"], diff))
    # 逐个备份与 main 做完整对比小结
    if main_ang is not None and len(rows) > 1:
        out.append("  -- 小结：")
        for f, err, r in rows:
            if r is None or f == "main.adofai":
                continue
            if r["ang"] and len(r["ang"]) == len(main_ang):
                k = sum(1 for x, y in zip(r["ang"], main_ang) if abs(x - y) > 1e-6)
                tag = "完全相同" if k == 0 and r["ev"] == ev_count(load(os.path.join(d, "main.adofai"))) else ("仅角度差 %d 格" % k)
                out.append("     %-42s %s" % (f, tag))
    out.append("")

text = "\n".join(out)
io.open(os.path.join(ROOT, ".workbuddy", "_levels_diag.txt"), "w", encoding="utf-8").write(text)
print("written")
