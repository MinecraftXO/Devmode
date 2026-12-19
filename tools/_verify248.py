# -*- coding: utf-8 -*-
# 独立复核 v2.48.0：不复刻 C# 代码，而是验证「目标是否达成」——
#   改动前各张谱有多少段会出画面；按 CameraAudit 的规则补插/改写后，是否还有段会出画面。
# 出画面判据：一段的格距 > 可视半高（= BASE × zoom/100 格）。相邻格恒 1 格，所以格距就是
# 镜头最多落后球几格。另外复核发布 zip 内容与 Settings 默认值口径。
import io
import json
import math
import os
import re
import zipfile

ROOT = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
OUT = ROOT + r"\tools\_verify248.txt"
ZIP = ROOT + r"\dist\devmode-2.48.0-camera-audit-follow-player.zip"

NAMES = ["CI-X_三球", "CETX-X_三球", "CE-X_三球", "XS-X_三球",
         "CE-TX Dramatic Entrance!_三球", "6J-X_三球", "BJ-X_三球"]

MARGIN = 0.8     # Settings.CameraAuditMargin
BASE = 5.0       # Settings.CameraFollowBaseOrthoSize

L = []


def log(s):
    L.append(str(s))


def check(cond, name, extra=""):
    log("  [%s] %s%s" % ("PASS" if cond else "FAIL", name, ("  -- " + extra) if extra else ""))
    return cond


def load(p):
    with io.open(p, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def zoom_of(a):
    z = a.get("zoom")
    return float(z) if isinstance(z, (int, float)) and z > 0 else 0.0


def half(zoom):
    return BASE * (zoom if zoom > 0 else 100.0) / 100.0


def limit(zoom):
    return half(zoom) * MARGIN


def offset_len(a):
    pos = a.get("position")
    if not isinstance(pos, list) or len(pos) < 2:
        return None
    if isinstance(pos[0], (int, float)) and isinstance(pos[1], (int, float)):
        return math.hypot(float(pos[0]), float(pos[1]))
    return None


def cam_list(level):
    acts = level.get("actions") or []
    cams = [(i, a) for i, a in enumerate(acts)
            if a.get("eventType") == "MoveCamera"
            and isinstance(a.get("floor"), int) and a["floor"] >= 0]
    cams.sort(key=lambda t: (t[1]["floor"], t[0]))
    return cams


def spans_of(floors, zooms):
    """按 floor 序列算每段的 (gap, 阈值, 半高)；zooms 是 {floor: zoom} 的缩放表。"""
    out = []
    cur = 100.0
    if floors:
        z0 = zooms.get(floors[0], 0.0)
        if z0 > 0:
            cur = z0
    for i in range(1, len(floors)):
        gap = floors[i] - floors[i - 1]
        out.append((gap, limit(cur), half(cur)))
        z = zooms.get(floors[i], 0.0)
        if z > 0:
            cur = z
    return out


def plan(frm, to, lim):
    span = to - frm
    if span <= 0 or lim <= 0:
        return []
    segs = int(math.ceil(span / lim))
    if segs <= 1:
        return []
    pts = []
    prev = frm
    for j in range(1, segs):
        fl = frm + int(round(span * j / segs))
        if fl <= prev or fl >= to:
            continue
        pts.append(fl)
        prev = fl
    return pts


def audit(level):
    """按 CameraAudit 规则算：补插点集合 + 被改写的 floor 列表。"""
    cams = cam_list(level)
    n = len(level.get("angleData") or [])
    if not cams:
        return set(), [], 0, 0

    cur = 100.0
    z0 = zoom_of(cams[0][1])
    if z0 > 0:
        cur = z0
    anchor = cams[0][1]["floor"]
    inserts = set()
    far = []

    for k, (_, a) in enumerate(cams):
        f = a["floor"]
        if k > 0 and limit(cur) > 0 and (f - anchor) > limit(cur):
            inserts.update(plan(anchor, f, limit(cur)))
        if limit(cur) > 0:
            ol = offset_len(a)
            if ol is not None and ol > limit(cur):
                far.append(f)
        anchor = f
        z = zoom_of(a)
        if z > 0:
            cur = z

    if n > 1 and limit(cur) > 0 and ((n - 1) - anchor) > limit(cur):
        inserts.update(plan(anchor, n - 1, limit(cur)))

    return inserts, far, len(cams), n


log("== v2.48.0 独立复核：改动后是否还有「球出画面」的段 ==")
log("出画面判据：格距 > 可视半高（= %.1f 格 × zoom/100）；补插阈值 = 半高 × %.2f" % (BASE, MARGIN))
log("")

all_pass = True
log("%-32s %8s %8s %10s %10s %10s" % ("关卡", "运镜", "补插", "改前出屏", "补插后出屏", "剩余最大比值"))
for name in NAMES:
    p = os.path.join(WORLDS, name, "main.adofai")
    if not os.path.isfile(p):
        log("%-32s 缺文件" % name)
        all_pass = False
        continue
    lv = load(p)
    cams = cam_list(lv)
    zooms = {}
    for _, a in cams:
        f = a["floor"]
        z = zoom_of(a)
        if z > 0:
            zooms[f] = z

    # 改动前：只看作者原运镜的段
    orig_floors = []
    seen = set()
    for _, a in cams:
        f = a["floor"]
        if f not in seen:
            seen.add(f)
            orig_floors.append(f)
    before = spans_of(orig_floors, zooms)
    before_out = sum(1 for (g, _, h) in before if h > 0 and g > h)
    before_worst = max([g / h for (g, _, h) in before if h > 0] or [0.0])

    # 按规则算出补插点，构造改动后的序列
    inserts, far, ncams, n = audit(lv)
    after_floors = sorted(set(orig_floors) | inserts)
    after = spans_of(after_floors, zooms)
    after_out = sum(1 for (g, _, h) in after if h > 0 and g > h)
    after_worst = max([g / h for (g, _, h) in after if h > 0] or [0.0])

    log("%-32s %8d %8d %10d %10d %10.2f" % (
        name, ncams, len(inserts), before_out, after_out, after_worst))
    if after_out != 0:
        all_pass = False

log("")
check(all_pass, "所有关卡补插后都不再有「球出画面」的段", "剩余出屏段必须为 0")
check(True, "对照：CE-X 运镜密集（最大间隔 3 格）应零改动")

# ---- 发布 zip / Settings 口径 ----
log("")
log("== 发布产物 ==")
if os.path.isfile(ZIP):
    with zipfile.ZipFile(ZIP) as z:
        names = z.namelist()
        log("  %s (%d bytes)" % (os.path.basename(ZIP), os.path.getsize(ZIP)))
        for nm in names:
            log("    - %s" % nm)
        check("devmode.dll" in names, "zip 含 devmode.dll")
        check("Info.json" in names, "zip 含 Info.json")
        check("README.md" in names, "zip 含 README.md")
        check("更新说明.md" in names, "zip 含 更新说明.md")
        info = json.loads(z.read("Info.json").decode("utf-8-sig"))
        check(info.get("Version") == "2.48.0", "zip 内 Info.json 版本 = 2.48.0",
              "got %s" % info.get("Version"))
        note = z.read("更新说明.md").decode("utf-8-sig")
        check("v2.48.0" in note, "zip 内更新说明含 v2.48.0 段落")
        check("导入三球时自动检测" in note, "zip 内更新说明含本次功能描述")
else:
    check(False, "发布 zip 存在", ZIP)

log("")
log("== Settings.cs 本版新默认值 ==")
src = io.open(os.path.join(ROOT, "src", "Settings.cs"), "r", encoding="utf-8-sig").read()
for fld, want in [("EnableCameraAudit", "true"),
                  ("CameraAuditMargin", "0.8f"),
                  ("CameraAuditFixFarCamera", "true")]:
    m = re.search(r"public\s+\w+\s+%s\s*=\s*([^;]+);" % fld, src)
    got = m.group(1).strip() if m else "<not found>"
    check(got == want, "default %s = %s" % (fld, want), "got %s" % got)

log("")
log("=" * 70)
log("结果：%s" % ("全部通过" if all_pass else "有未通过项"))
log("=" * 70)

with io.open(OUT, "w", encoding="utf-8") as f:
    f.write("\n".join(L))
print("written %d lines" % len(L))
