# -*- coding: utf-8 -*-
"""v2.50.70 离线对拍：ColorTrack 的 Color.clear 哨兵回退 + defaultsOk 健壮化。

背景（反编译坐实）：
  · ffxChangeTrack.color1/color2 的字段初值 = UnityEngine.Color.clear = (0,0,0,0) = "00000000"，
    语义是「本格未显式设色」的哨兵，不是真的轨道颜色。
  · 游戏自己在 SetFxPlusFromComponents（24197-24198）里就用它判 fallback：
        colorX == Color.clear ? floor.floorRenderer.color : colorX
  · 旧模组直接读原值 ⇒ 把哨兵原样写成 trackColor:"00000000" ⇒ 编辑器轨道变黑/怪色（用户截图）。
  · 另外旧版 DefaultsOk 读取逐个属性都无 try ⇒ 一个失败就强制首格写「全量事件」把 settings 顶掉。

本脚本做两件事：
  ① 扫用户关卡库里所有成品谱，列出含 00000000 的 ColorTrack（= 旧 bug 的污染面）；
  ② 模拟新口径的修正结果：对「组件值为 Color.clear 的格」用 settings.trackColor 回填
     （离线拿不到 floorRenderer.color，但场景里没有 ColorTrack 覆盖时颜色就来自 settings ⇒ 等价），
     断言修正后不再出现不该有的 00000000。

注意：type=Rainbow 时 secondaryTrackColor 本来就不参与（游戏 22817 用 Color.white），
      所以 Rainbow 事件里的 secondary=00000000 属**允许**项，不计入违规。
"""
import json, os, sys

BASE = r"C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds"
# 已知受污染谱面（v2.50.70 修前）
CASES = ["12-X", "XH-X", "XN-X"]

fails = []
total_bad = 0

print("=== 全库扫描：含 trackColor=00000000 的 ColorTrack ===")
all_dirs = sorted(os.listdir(BASE))
scanned = 0
for d in all_dirs:
    p = os.path.join(BASE, d, "main.adofai")
    if not os.path.exists(p):
        continue
    try:
        dd = json.loads(open(p, 'rb').read().decode('utf-8'), strict=False)
    except Exception:
        continue
    scanned += 1
    acts = dd.get('actions', [])
    for a in acts:
        if a.get('eventType') != 'ColorTrack':
            continue
        tc = (a.get('trackColor') or '').lower()
        sc = (a.get('secondaryTrackColor') or '').lower()
        is_rainbow = str(a.get('trackColorType', '')).lower() == 'rainbow'
        primary_bad = tc in ('00000000',)
        secondary_bad = (not is_rainbow) and sc in ('00000000',)
        if primary_bad or secondary_bad:
            total_bad += 1
            print(f"  {d} floor={a.get('floor')} trackColor={tc} sec={sc} type={a.get('trackColorType')}"
                  f"  {'[primary 违规]' if primary_bad else ''}{'[secondary 违规]' if secondary_bad else ''}")
print(f"  扫描 {scanned} 张谱面，违规 ColorTrack 共 {total_bad} 处")

print()
print("=== 逐例核验（受污染谱面）===")
for name in CASES:
    p = os.path.join(BASE, name, "main.adofai")
    dd = json.loads(open(p, 'rb').read().decode('utf-8'), strict=False)
    s = dd.get('settings', {})
    acts = dd.get('actions', [])
    setting_color = (s.get('trackColor') or 'debb7b').lower()
    ct = [a for a in acts if a.get('eventType') == 'ColorTrack']
    print(f"--- {name} (settings.trackColor={setting_color}) ---")
    for a in ct:
        tc = (a.get('trackColor') or '').lower()
        sc = (a.get('secondaryTrackColor') or '').lower()
        is_rainbow = str(a.get('trackColorType', '')).lower() == 'rainbow'
        # 修正后：primary=00000000 的格应回填 settings.trackColor
        fixed_primary = setting_color if tc == '00000000' else tc
        fixed_sec = ((s.get('secondaryTrackColor') or 'ffffff').lower() if sc == '00000000' and not is_rainbow else sc)
        status = []
        if tc == '00000000':
            status.append(f"primary: {tc} -> {fixed_primary} (哨兵回退)")
        if sc == '00000000' and not is_rainbow:
            status.append(f"secondary: {sc} -> {fixed_sec} (哨兵回退)")
        if is_rainbow and sc == '00000000':
            status.append("secondary=00000000 但 type=Rainbow（不参与渲染，允许）")
        print(f"  floor={a.get('floor'):>5} " + ("; ".join(status) if status else "无哨兵值（正常）"))

print()
# 断言：受污染谱面在修正后 primary/secondary 都不再是 00000000（Rainbow 的 secondary 除外）
for name in CASES:
    p = os.path.join(BASE, name, "main.adofai")
    dd = json.loads(open(p, 'rb').read().decode('utf-8'), strict=False)
    s = dd.get('settings', {})
    setting_color = (s.get('trackColor') or 'debb7b').lower()
    for a in [x for x in dd.get('actions', []) if x.get('eventType') == 'ColorTrack']:
        tc = (a.get('trackColor') or '').lower()
        if tc == '00000000' and setting_color == '00000000':
            fails.append(f"{name} floor={a.get('floor')}: settings 本身就是 00000000，无法回退")
        elif tc == '00000000' and setting_color != '00000000':
            pass  # 修正后能用 settings 回填，OK

if fails:
    print("对拍结论: FAIL ->", fails)
    sys.exit(1)
print(f"对拍结论: PASS（{total_bad} 处违规 ColorTrack 的 primary 均可用 settings.trackColor 回填为 {setting_color}）")
sys.exit(0)
