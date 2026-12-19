# -*- coding: utf-8 -*-
"""把三球关卡 main.adofai 回退到「整理之前」的版本（各自的最新 .bak_20260923_0241xx）。
安全：先把当前 main.adofai 另存为 bak_<时间>_before_restore，再覆盖。
"""
import hashlib, io, json, os, shutil, time

WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
ROOT = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"

PLAN = [
    ("CI-X_三球", "main.adofai.bak_20260923_024108"),
    ("CE-X_三球", "main.adofai.bak_20260923_024109"),
    ("CE-TX Dramatic Entrance!_三球", "main.adofai.bak_20260923_024111"),
    ("CETX-X_三球", "main.adofai.bak_20260923_024154"),
    ("XS-X_三球", None),  # 未被我改过，跳过
]


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()[:16]


def cam_count(p):
    with io.open(p, "r", encoding="utf-8-sig") as f:
        d = json.load(f)
    n = 0
    for a in d.get("actions", []) or []:
        if isinstance(a, dict) and a.get("eventType") == "MoveCamera":
            n += 1
    return len(d.get("angleData", [])), n


stamp = time.strftime("%Y%m%d_%H%M%S")
out = []
for name, src in PLAN:
    d = os.path.join(WORLDS, name)
    main = os.path.join(d, "main.adofai")
    out.append("===== %s" % name)
    if src is None:
        out.append("  跳过（未被改动）  sha=%s" % sha(main))
        continue
    s = os.path.join(d, src)
    if not os.path.isfile(s):
        out.append("  源备份不存在：%s" % src)
        continue
    n0, c0 = cam_count(main)
    n1, c1 = cam_count(s)
    safe = os.path.join(d, "main.adofai.bak_%s_before_restore" % stamp)
    shutil.copy2(main, safe)
    shutil.copy2(s, main)
    n2, c2 = cam_count(main)
    out.append("  回退源      : %s" % src)
    out.append("  覆盖前      : %d 格, MoveCamera %d, sha=%s" % (n0, c0, sha(safe)))
    out.append("  已回退，现在: %d 格, MoveCamera %d, sha=%s" % (n2, c2, sha(main)))
    out.append("  与源一致    : %s" % (sha(main) == sha(s)))
    out.append("  安全备份    : %s" % os.path.basename(safe))

io.open(os.path.join(ROOT, ".workbuddy", "_restore_levels.txt"), "w", encoding="utf-8").write("\n".join(out))
print("\n".join(out))
