# -*- coding: utf-8 -*-
"""CI-X 装饰 / MoveDecorations 盘点：
1) 作者是否用过 visible 字段（MoveDecorations.visible / 装饰自身 visible）
2) 装饰图片分布（找出红框里的蜂窝/六边形）
3) MoveDecorations 对装饰做过的淡出（opacity 目标）
只读。"""
import json, os, sys, collections

GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
ROOT_CIX = os.path.join(GAME, "CI-X")  # 现已被写回成三球版
EXP_ORIG = os.path.join(GAME, r"Mods\devmode\exports\planets_original_20260925_011202_499.adofai")
MOD_EXPORT = os.path.join(GAME, r"Mods\devmode\exports\CI-X_三球.adofai")

def load(p):
    if not os.path.exists(p):
        return None
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)

def norm(d):
    """adofai 顶层可能是 list[LevelData] 或单个 dict"""
    if isinstance(d, list):
        return d[0], len(d)
    return d, 1

out = []
def w(s=""):
    out.append(str(s))

for label, path in [("root CI-X(现三球)", ROOT_CIX),
                    ("原谱留档(两球)", EXP_ORIG),
                    ("模组导出 CI-X_三球", MOD_EXPORT)]:
    d = load(path)
    w("=" * 70)
    if d is None:
        w("[%s] 不存在: %s" % (label, path))
        continue
    lv, n = norm(d)
    w("[%s] %s" % (label, path))
    w("  pathData 格数=%s  actions=%d  decorations=%d  顶层条目=%d"
      % (len(lv.get("pathData", [])), len(lv.get("actions", [])),
         len(lv.get("decorations", [])), n))

    # settings 关键项
    st = lv.get("settings", {})
    for k in ("song", "bpm", "offset", "planetEase", "planetEaseParts", "angleOffset", "artist", "specialArtistType"):
        if k in st:
            w("  settings.%s = %r" % (k, st[k]))

    # ---- 装饰 ----
    decos = lv.get("decorations", [])
    img_counter = collections.Counter()
    invisible = 0
    no_visible_key = 0
    for de in decos:
        img = de.get("decorationImage", "")
        img_counter[img] += 1
        if de.get("visible") is False:
            invisible += 1
        if "visible" not in de:
            no_visible_key += 1
    w("  --- 装饰 ---")
    w("  自带 visible=false 的装饰: %d / %d  (缺 visible 键: %d)"
      % (invisible, len(decos), no_visible_key))
    w("  图片种类 %d，Top 15:" % len(img_counter))
    for img, c in img_counter.most_common(15):
        w("    %4d  %s" % (c, img))

    # ---- MoveDecorations ----
    md = [a for a in lv.get("actions", []) if a.get("eventType") == "MoveDecorations"]
    md_vis = [a for a in md if "visible" in a]
    md_vis_false = [a for a in md_vis if a.get("visible") is False]
    md_op = [a for a in md if "opacity" in a]
    w("  --- MoveDecorations ---")
    w("  总数 %d；带 visible 键 %d（其中 false %d）；带 opacity 键 %d"
      % (len(md), len(md_vis), len(md_vis_false), len(md_op)))
    if md:
        keys = collections.Counter()
        for a in md:
            for k in a.keys():
                keys[k] += 1
        w("  字段出现次数: %s" % dict(keys.most_common()))
    # 展示几条 visible=false 的样例
    for a in md_vis_false[:5]:
        w("    visible=false 样例: floor=%s tag=%r %s"
          % (a.get("floor"), a.get("tag"),
             {k: v for k, v in a.items() if k not in ("floor", "eventType")}))
    # 是否有 opacity 目标 = 0 的（淡出）
    fadeout = [a for a in md if a.get("opacity") == 0]
    w("  opacity 目标 = 0（淡出）的事件: %d" % len(fadeout))

sys.stdout.reconfigure(encoding="utf-8")
print("\n".join(out))
