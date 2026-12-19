#!/usr/bin/env python3
# v2.50.110 静态验收：去球环 / 球大小 / 球+粒子透明度 / 拖尾透明度。
# 检查点覆盖：Settings 字段、面板卡片、补丁目标、双记录算法接线、文档版本。
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = []
def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond: fails.append(name)

def read(rel):
    p = os.path.join(ROOT, rel)
    return open(p, encoding="utf-8", errors="replace").read() if os.path.exists(p) else ""

settings = read("src/Settings.cs")
main = read("src/Main.cs")
pvt = read("src/PlanetVisualTweaks.cs")
info = read("Info.json")
notes = read("docs/更新说明.md")
readme = read("README.md")

# --- 1. Settings 八个字段（4 开关 + 4 倍率；球透明度含两个倍率） ---
check("settings: HideBallRing", re.search(r"\bbool HideBallRing;", settings))
check("settings: EnableBallVisualScale", re.search(r"\bbool EnableBallVisualScale;", settings))
check("settings: BallVisualScale default 1", re.search(r"float BallVisualScale = 1f;", settings))
check("settings: EnableBallVisualAlpha", re.search(r"\bbool EnableBallVisualAlpha;", settings))
check("settings: BallVisualAlpha default 1", re.search(r"float BallVisualAlpha = 1f;", settings))
check("settings: BallParticleAlpha default 1", re.search(r"float BallParticleAlpha = 1f;", settings))
check("settings: EnableTrailAlpha", re.search(r"\bbool EnableTrailAlpha;", settings))
check("settings: TrailAlpha default 1", re.search(r"float TrailAlpha = 1f;", settings))

# --- 2. 面板卡片：8 个控件恒定绘制 ---
check("panel: card group basic.ballvisual", 'CardGroup("basic.ballvisual"' in main)
for sw in ["HideBallRing", "EnableBallVisualScale", "EnableBallVisualAlpha", "EnableTrailAlpha"]:
    check("panel: switch " + sw, ("Settings." + sw + " = UmmTheme.Switch") in main)
for sl in ["BallVisualScale", "BallVisualAlpha", "BallParticleAlpha", "TrailAlpha"]:
    check("panel: slider " + sl, ("Settings." + sl + " = UmmTheme.Slider") in main)
check("panel: GUI.enabled guard", main.count("GUI.enabled = prevEnabled && Settings.") >= 3)
check("panel: restore GUI.enabled", main.count("GUI.enabled = prevEnabled;") >= 3)
check("panel: status line", "PlanetVisualTweaks.LastStatus" in main)
check("panel: pct helper", "BallVisualAlphaPct" in main)

# --- 3. 每帧 Configure + 关闭/卸载 Reset ---
check("hook: Configure per frame", "PlanetVisualTweaks.Configure(Settings)" in main)
check("hook: Reset on toggle off", "PlanetVisualTweaks.Reset();" in main)
check("hook: Reset on unload", main.count("PlanetVisualTweaks.Reset();") >= 2)

# --- 4. 补丁目标：scrPlanet.Update / PlanetRenderer.LateUpdate ---
check("patch: scrPlanet Update target", 'AccessTools.Method(t, "Update", Type.EmptyTypes)' in pvt and '"scrPlanet"' in pvt)
check("patch: PlanetRenderer LateUpdate target", 'AccessTools.Method(t, "LateUpdate", Type.EmptyTypes)' in pvt and '"PlanetRenderer"' in pvt)
check("patch: two HarmonyPatch classes", pvt.count("[HarmonyPatch]") >= 2)
check("patch: Postfix hooks", pvt.count("[HarmonyPostfix]") >= 2)

# --- 5. 双记录语义：不累积三要素 ---
check("logic: ColorSlot AppliedAlpha", re.search(r"float AppliedAlpha;", pvt))
check("logic: rebase on alpha change", "Mathf.Abs(alpha - slot.AppliedAlpha) > Eps" in pvt)
check("logic: skip when unchanged", "SameColor(current, slot.LastWritten)" in pvt)
check("logic: capture game rewrite", "slot.Original = current;" in pvt)
check("logic: scale always resets by game", "每帧先把 transform 设回" in pvt)

# --- 6. 让位边界：四项原样时不接管 ---
check("respect: no-op when all default", "四项均为原样；不接管任何游戏写入" in pvt)
check("respect: ring only disables LineRenderer", "ring.enabled = false" in pvt and "不 SetActive" in pvt.replace("不\n", "") or "LineRenderer.enabled" in pvt)
check("respect: try/catch guards", pvt.count("catch (Exception e)") >= 2)

# --- 7. 版本与文档 ---
check("version Info.json 2.50.110", '"Version": "2.50.110"' in info)
check("notes has 2.50.110", "v2.50.110" in notes)
check("readme has 2.50.110", "2.50.110" in readme)

print("\n=== %d checks, %d failed ===" % (len(fails) + sum(1 for _ in []), len(fails)))
if fails:
    print("FAILURES:", ", ".join(fails))
    sys.exit(1)
print("ALL PASS")
