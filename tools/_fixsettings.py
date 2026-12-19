# -*- coding: utf-8 -*-
"""把游戏内 Settings.xml 的 EnableTrackUntangle 定为 false（并补迁移标记），
这样「换算后自动整理轨道」立刻关闭，不必等迁移逻辑。带备份 + XML 校验。"""
import io
import os
import shutil
import time
import xml.etree.ElementTree as ET

SX = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\Settings.xml"
ROOT = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"

out = []
old = "<EnableTrackUntangle>true</EnableTrackUntangle>"
new = "<EnableTrackUntangle>false</EnableTrackUntangle>\n  <TrackUntangleMigrated>true</TrackUntangleMigrated>"

txt = io.open(SX, encoding="utf-8-sig").read()
out.append("原值 true 出现次数 = %d" % txt.count(old))

if "<TrackUntangleMigrated>" in txt:
    out.append("已存在 TrackUntangleMigrated，放弃修改（避免重复插入）")
    changed = False
else:
    if txt.count(old) != 1:
        raise SystemExit("anchor count != 1, abort")
    bak = SX + ".bak_" + time.strftime("%Y%m%d_%H%M%S")
    shutil.copy2(SX, bak)
    out.append("备份：" + bak)
    txt2 = txt.replace(old, new)
    # 先校验 XML 合法再落盘
    ET.fromstring(txt2.encode("utf-8"))
    io.open(SX, "w", encoding="utf-8-sig").write(txt2)
    out.append("已写入：EnableTrackUntangle=false, TrackUntangleMigrated=true")
    changed = True

# 复核
chk = io.open(SX, encoding="utf-8-sig").read()
ET.fromstring(chk.encode("utf-8"))
def val(k):
    import re
    m = re.search("<%s>([^<]*)</%s>" % (k, k), chk)
    return m.group(1) if m else "<缺失>"
for k in ("EnableTrackUntangle", "TrackUntangleMigrated", "UntangleMaxSeconds",
          "UntangleMirrorOnly", "EnableGameplayOverrides",
          "EnableAprilFoolJoker", "EnableAprilFoolSwirl", "EnableTripleBall"):
    out.append("  %-26s = %s" % (k, val(k)))
out.append("XML 解析：OK（修改后仍合法）")

io.open(os.path.join(ROOT, ".workbuddy", "_sx.txt"), "w", encoding="utf-8").write("\n".join(out))
print("changed=%s" % changed)
