# -*- coding: utf-8 -*-
"""验证 MigratePathData 的镜像实现：
   1) 用真实含 angleData 的谱面做往返测试（angle -> pathData 字符 -> 迁移回 angle）
   2) 检查 3296306648 的 main/backup/bak 各是什么格式（找 ground truth）
"""
import os, re, glob, json, time

L = []
def add(s=""):
    L.append(str(s))

# ---- 游戏原表（逐字抄自 Assembly-CSharp.decompiled.cs 171625-171657）----
CHAR2ANG = {
    'R': 0.0, 'E': 45.0, 'U': 90.0, 'Q': 135.0, 'L': 180.0, 'Z': 225.0,
    'D': 270.0, 'C': 315.0, 'B': 300.0, 'T': 60.0, 'G': 120.0, 'F': 240.0,
    'J': 30.0, 'H': 150.0, 'N': 210.0, 'M': 330.0, 'p': 15.0, 'o': 75.0,
    'q': 105.0, 'W': 165.0, 'x': 195.0, 'V': 255.0, 'Y': 285.0, 'A': 345.0,
    '!': 999.0,
}
ANG2CHAR = {v: k for k, v in CHAR2ANG.items()}

REL = {'5': 72.0, '6': -72.0, '7': 52.0, '8': -52.0, '9': -30.0,
       'h': 120.0, 'j': -120.0, 't': 60.0, 'y': 300.0}

def migrate_pathdata(path_data):
    """逐行镜像 FloorHelper.MigratePathData（171596-171623）"""
    out = []
    num = 0.0
    for c in path_data:
        if c in CHAR2ANG:
            angle = CHAR2ANG[c]
        else:
            angle = num + REL.get(c, 0.0)
        out.append(angle)
        num = angle
    return out

# ---------- 1) 往返测试 ----------
add("=== 往返测试：真实 angleData -> pathData 字符 -> 迁移回 angle ===")
add("（只有所有角度都是 15° 整数倍、且无 999 之外的怪值时才能往返；用来验证表与算法）")
add("")

cands = []
cands += glob.glob(r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\*\main.adofai")
cands += glob.glob(r"D:\steam\steamapps\workshop\content\977950\*\main.adofai")

re_ang = re.compile(r'"angleData"\s*:\s*\[')
total_ok = total_skip = 0
for p in cands:
    try:
        text = open(p, "rb").read().decode("utf-8-sig", errors="replace")
    except Exception:
        continue
    m = re_ang.search(text)
    if not m:
        continue
    j = text.find("[", m.end() - 1)
    # 括号配平取数组文本
    depth = 0
    k = j
    while k < len(text):
        if text[k] == "[":
            depth += 1
        elif text[k] == "]":
            depth -= 1
            if depth == 0:
                break
        k += 1
    arr_text = text[j + 1:k]
    nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", arr_text)]
    if len(nums) < 2:
        continue
    # 只取前 400 格做测试（够验证），要求全是 15 的倍数
    probe = nums[:400]
    bad = [a for a in probe if abs((a / 15.0) - round(a / 15.0)) > 1e-6]
    if bad:
        total_skip += 1
        continue
    pd = "".join(ANG2CHAR.get(round(a, 4), "?") for a in probe)
    if "?" in pd:
        total_skip += 1
        continue
    back = migrate_pathdata(pd)
    same = all(abs(back[i] - probe[i]) < 1e-6 for i in range(len(probe)))
    total_ok += 1
    add("  %-6s %-46s n=%d  往返%s" % ("OK" if same else "FAIL",
        os.path.basename(os.path.dirname(p))[:46], len(probe), "一致" if same else "不一致!"))
    if not same:
        for i in range(len(probe)):
            if abs(back[i] - probe[i]) > 1e-6:
                add("      第一处差异 i=%d  orig=%s  back=%s" % (i, probe[i], back[i]))
                break
        break
    if total_ok >= 12:
        break
add("  往返一致 %d 个文件；因含非 15° 倍数角度跳过 %d 个（正常）" % (total_ok, total_skip))

# ---------- 2) 3296306648 现场 ----------
add("")
add("=== 3296306648（Wild! West! Showdown!）目录全貌 ===")
D = r"D:\steam\steamapps\workshop\content\977950\3296306648"
for f in sorted(os.listdir(D)):
    fp = os.path.join(D, f)
    if os.path.isfile(fp):
        add("  %-70s %9d  %s" % (f, os.path.getsize(fp), time.strftime("%m-%d %H:%M:%S", time.localtime(os.path.getmtime(fp)))))

for name in sorted(os.listdir(D)):
    if not (name.endswith(".adofai") or ".bak" in name):
        continue
    fp = os.path.join(D, name)
    raw = open(fp, "rb").read()
    text = raw.decode("utf-8-sig", errors="replace")
    ver = re.search(r'"version"\s*:\s*(\d+)', text)
    leg = re.search(r'"legacySpriteTiles"\s*:\s*(true|false)', text)
    has_ang = bool(re.search(r'"angleData"\s*:', text))
    has_path = bool(re.search(r'"pathData"\s*:', text))
    mc = len(re.findall(r'"MoveCamera"', text))
    cm = len(re.findall(r'"relativeTo"\s*:\s*"Player"', text))
    add("")
    add("  --- %s ---" % name)
    add("      size=%d  version=%s  legacySpriteTiles=%s  angleKey=%s( len? )  pathKey=%s" %
        (len(raw), ver.group(1) if ver else "?", leg.group(1) if leg else "-", has_ang, has_path))
    add("      MoveCamera 出现 %d 次；relativeTo=Player 出现 %d 次" % (mc, cm))
    if has_path:
        pm = re.search(r'"pathData"\s*:\s*"((?:[^"\\]|\\.)*)"', text)
        if pm:
            add("      pathData 长度 = %d，前 60 字符 = %s" % (len(pm.group(1)), pm.group(1)[:60]))
    if has_ang:
        m2 = re_ang.search(text)
        j = text.find("[", m2.end() - 1)
        depth = 0; k = j
        while k < len(text):
            if text[k] == "[": depth += 1
            elif text[k] == "]":
                depth -= 1
                if depth == 0: break
            k += 1
        add("      angleData 长度 = %d" % (len(re.findall(r"-?\d+(?:\.\d+)?", text[j+1:k]))))

open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_mig.txt", "w", encoding="utf-8").write("\n".join(L))
print("ok")
