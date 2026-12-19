# -*- coding: utf-8 -*-
"""把 4 张三球成品的 angleData 换回「纯第一个版本」（未整理）的值。

只换 angleData，其它字段（运镜 MoveCamera、其余事件、装饰、资源引用）一格不动 —— 所以
用户当前的运镜全部保留。每张都会先备份 main.adofai，写完再用独立指标复核。

来源（都有独立证据，见 .workbuddy\\_validate_raw.txt / _exports_survey.txt）：
  CE-X    本地 raw 备份 CE-X_三球\\backup.adofai             raw=32/208，MoveCamera 238/事件 3026 与当前一致
  CETX-X  本地 raw 备份 main.adofai.bak_20260923_013543      raw=4/233（与模组导出的纯输出角度差=0）
  CE-TX   本地 raw 备份 main.adofai.bak_20260923_013439      raw=4/233
  XS-X    模组记录的换算前输入 planets_original_20260923_004127_450 重算 → raw=41/192
          （重算方法已对拍：与模组自己的纯输出逐格一致，最大偏差 0.000°）
"""
import importlib.util
import io
import json
import os
import re
import shutil
import sys
import time

ROOT = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
EXPORTS = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports"
sys.path.insert(0, os.path.join(ROOT, "tools"))
import untangle  # noqa: E402

spec = importlib.util.spec_from_file_location("refcore", os.path.join(ROOT, ".workbuddy", "ref", "refcore.py"))
refcore = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refcore)

FOLDER = {
    "CE-X": "CE-X_三球",
    "CETX-X": "CETX-X_三球",
    "CE-TX": "CE-TX Dramatic Entrance!_三球",
    "XS-X": "XS-X_三球",
}
SOURCES = {
    "CE-X": ("text", os.path.join(WORLDS, "CE-X_三球", "backup.adofai")),
    "CETX-X": ("text", os.path.join(WORLDS, "CETX-X_三球", "main.adofai.bak_20260923_013543")),
    "CE-TX": ("text", os.path.join(WORLDS, "CE-TX Dramatic Entrance!_三球", "main.adofai.bak_20260923_013439")),
    "XS-X": ("derive", os.path.join(EXPORTS, "planets_original_20260923_004127_450.adofai")),
}

AD_RE = re.compile(r'("angleData"\s*:\s*\[)(.*?)(\])', re.S)


def read(path):
    b = open(path, "rb").read()
    bom = b[:3] == b"\xef\xbb\xbf"
    return b.decode("utf-8-sig"), bom


def write(path, text, bom):
    data = text.encode("utf-8")
    if bom:
        data = b"\xef\xbb\xbf" + data
    open(path, "wb").write(data)


def metrics_of_text(text):
    d = json.loads(text)
    a = [float(x) for x in (d.get("angleData") or [])]
    m = untangle.metrics(a)
    cam = sum(1 for x in (d.get("actions") or []) if isinstance(x, dict) and x.get("eventType") == "MoveCamera")
    return m, cam, len(d.get("actions") or [])


def derive_angles(src):
    lv = refcore.Level(json.load(io.open(src, encoding="utf-8-sig")))
    lv.loadLevelFromMain()
    lv.setPlanets(1, lv.length, 3)
    lv.convertByPlanets()
    return [float(x) for x in lv.main["angleData"]]


def numstr(v):
    if abs(v - round(v)) < 1e-9:
        return str(int(round(v)))
    return ("%.4f" % v).rstrip("0").rstrip(".")


out = []
ok_all = True
for tag, (mode, src) in SOURCES.items():
    tgt = os.path.join(WORLDS, FOLDER[tag], "main.adofai")
    out.append("=" * 70)
    out.append("### " + tag)
    if not os.path.isfile(tgt) or not os.path.isfile(src):
        out.append("  缺文件，跳过 (tgt=%s src=%s)" % (os.path.isfile(tgt), os.path.isfile(src)))
        ok_all = False
        continue

    tgt_text, tgt_bom = read(tgt)
    m_before, cam_before, ev_before = metrics_of_text(tgt_text)

    # 取出 raw 的 angleData 文本/数值
    if mode == "text":
        src_text, _ = read(src)
        mm = AD_RE.search(src_text)
        if not mm:
            out.append("  源文件里找不到 angleData，跳过")
            ok_all = False
            continue
        raw_inner = mm.group(2)
    else:
        vals = derive_angles(src)
        raw_inner = ", ".join(numstr(v) for v in vals)

    tm = AD_RE.search(tgt_text)
    if not tm:
        out.append("  目标里找不到 angleData，跳过")
        ok_all = False
        continue

    new_text = tgt_text[:tm.start(2)] + raw_inner + tgt_text[tm.end(2):]

    m_after, cam_after, ev_after = metrics_of_text(new_text)
    out.append("  改前：dup=%3d tangle=%3d MoveCamera=%3d 事件=%4d"
               % (m_before["dup"], m_before["tangle"], cam_before, ev_before))
    out.append("  改后：dup=%3d tangle=%3d MoveCamera=%3d 事件=%4d"
               % (m_after["dup"], m_after["tangle"], cam_after, ev_after))
    if m_after["n"] != m_before["n"]:
        out.append("  ✗ 格数被改动（%d→%d），放弃写盘" % (m_before["n"], m_after["n"]))
        ok_all = False
        continue
    if cam_after != cam_before or ev_after != ev_before:
        out.append("  ✗ 运镜/事件数被改动，放弃写盘")
        ok_all = False
        continue

    bak = tgt + ".bak_raw_" + time.strftime("%Y%m%d_%H%M%S")
    shutil.copy2(tgt, bak)
    write(tgt, new_text, tgt_bom)
    out.append("  已写盘（备份 %s）" % os.path.basename(bak))

    # 落盘后复核
    back_text, _ = read(tgt)
    m_v, cam_v, ev_v = metrics_of_text(back_text)
    out.append("  复核：dup=%3d tangle=%3d MoveCamera=%3d 事件=%4d  %s"
               % (m_v["dup"], m_v["tangle"], cam_v, ev_v,
                  "与预期一致" if (m_v["dup"], m_v["tangle"]) == (m_after["dup"], m_after["tangle"]) else "不一致!"))

text = "\n".join(out)
io.open(os.path.join(ROOT, ".workbuddy", "_restore_raw.txt"), "w", encoding="utf-8").write(text)
print("written; ok=%s" % ok_all)
