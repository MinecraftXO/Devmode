#!/usr/bin/env python3
# v2.50.111 验收：球外观调节的自检优化版。
# A. 源码结构：Settings / 面板 / 补丁目标 / 还原路径 / 字段名对照 / 版本文档
# B. 离线状态机：Track 双记录、TrackGradient、RestoreAll、开关跳变、多通道组合
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = []
def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (("  [" + detail + "]") if detail and not cond else ""))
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

print("--- A. 源码结构 ---")
# A1 Settings 八个字段
for field, decl in [
    ("HideBallRing", r"\bbool HideBallRing;"),
    ("EnableBallVisualScale", r"\bbool EnableBallVisualScale;"),
    ("BallVisualScale", r"float BallVisualScale = 1f;"),
    ("EnableBallVisualAlpha", r"\bbool EnableBallVisualAlpha;"),
    ("BallVisualAlpha", r"float BallVisualAlpha = 1f;"),
    ("BallParticleAlpha", r"float BallParticleAlpha = 1f;"),
    ("EnableTrailAlpha", r"\bbool EnableTrailAlpha;"),
    ("TrailAlpha", r"float TrailAlpha = 1f;"),
]:
    check("settings: " + field, re.search(decl, settings) is not None)

# A2 面板恒定控件
check("panel: card group", 'CardGroup("basic.ballvisual"' in main)
for sw in ["HideBallRing", "EnableBallVisualScale", "EnableBallVisualAlpha", "EnableTrailAlpha"]:
    check("panel: switch " + sw, ("Settings." + sw + " = UmmTheme.Switch") in main)
for sl in ["BallVisualScale", "BallVisualAlpha", "BallParticleAlpha", "TrailAlpha"]:
    check("panel: slider " + sl, ("Settings." + sl + " = UmmTheme.Slider") in main)
check("panel: enabled guards", main.count("GUI.enabled = prevEnabled && Settings.") >= 3)
check("panel: enabled restore", main.count("GUI.enabled = prevEnabled;") >= 3)
check("panel: status line", "PlanetVisualTweaks.LastStatus" in main)

# A3 接线
check("hook: Configure per frame", "PlanetVisualTweaks.Configure(Settings)" in main)
check("hook: Reset twice", main.count("PlanetVisualTweaks.Reset();") >= 2)

# A4 补丁目标
check("patch: scrPlanet.Update", 'AccessTools.Method(t, "Update", Type.EmptyTypes)' in pvt and '"scrPlanet"' in pvt)
check("patch: PlanetRenderer.LateUpdate", 'AccessTools.Method(t, "LateUpdate", Type.EmptyTypes)' in pvt and '"PlanetRenderer"' in pvt)
check("patch: two patches", pvt.count("[HarmonyPatch]") >= 2 and pvt.count("[HarmonyPostfix]") >= 2)

# A5 字段名对照（与 decomp_now/PlanetRenderer.cs / PlanetSprite.cs / scrPlanet.cs 逐字核对）
for f in ["planetRenderer", '"ring"', '"sprite"', '"meshRenderer"', '"glow"',
          '"faceSprite"', '"faceDetails"', '"samuraiSprite"',
          '"coreParticles"', '"sparks"', '"tailParticles"']:
    check("field: " + f, f in pvt)

# A6 v2.50.111 新修复：还原路径
check("fix: RestoreAll defined", "private static void RestoreAll()" in pvt)
check("fix: Reset calls RestoreAll", "internal static void Reset()\n        {\n            RestoreAll();" in pvt)
check("fix: switch OFF triggers restore", "prevRingHidden && !newRing" in pvt and "RestoreAll();" in pvt)
check("fix: Config init guard", "configInitialized" in pvt)
check("fix: ring original captured", "ringOriginals[ring] = ring.enabled" in pvt)
check("fix: ring restore", "kv.Key.enabled = kv.Value" in pvt)
check("fix: scale applied recorded", "scaleApplied[t] = ballScaleMul" in pvt)
check("fix: scale restore divides", "s.x / kv.Value" in pvt)
check("fix: slot keeps Write", "internal Action<Color> Write;" in pvt and "slot.Write = write;" in pvt)
check("fix: slot keeps WriteAlphas", "internal Action<float[]> WriteAlphas;" in pvt)
check("fix: rendererStates cleared", "rendererStates.Clear();" in pvt)
check("fix: ringOriginals cleared", "ringOriginals.Clear();" in pvt)
check("fix: scaleApplied cleared", "scaleApplied.Clear();" in pvt)

# A7 粒子与渐变写法
check("particle: MinMaxGradient via reflection", "Activator.CreateInstance(startMmg.GetType()" in pvt)
check("particle: main written back", "mainProp.SetValue(ps, main, null)" in pvt)
check("gradient: TwoGradients both handled", '"gradientMin"' in pvt and '"gradientMax"' in pvt)
check("gradient: getter exceptions isolated", pvt.count("该渐变在此模式不可用") >= 1 and pvt.count("同上") >= 1)
check("gradient: rebase from OriginalAlphas", "baseAlphas = slot.OriginalAlphas;" in pvt)
check("gradient: restore writes alphas", "slot.WriteAlphas(slot.OriginalAlphas)" in pvt)

# A8 让位边界
check("respect: no-op when all default", "四项均为原样；不接管任何游戏写入" in pvt)
check("respect: try/catch guards", pvt.count("catch (Exception") >= 4)

# A9 版本与文档
check("version Info.json 2.50.111", '"Version": "2.50.111"' in info)
check("notes has 2.50.111", "v2.50.111" in notes)
check("readme has 2.50.111", "2.50.111" in readme)

print("--- B. 离线状态机 ---")
EPS = 0.0005

class Slot:
    def __init__(self):
        self.Has = False
        self.Original = None
        self.LastWritten = None
        self.AppliedAlpha = 0.0
        self.Write = None
        self.OriginalAlphas = None
        self.LastAlphas = None
        self.WriteAlphas = None

class World:
    def __init__(self):
        self.slots = {}
        self.rings = {}
        self.scales = {}
    def slot(self, k):
        if k not in self.slots: self.slots[k] = Slot()
        return self.slots[k]
    def track(self, k, current, alpha, write):
        s = self.slot(k); s.Write = write
        if not s.Has:
            adj = current * alpha; write(adj)
            s.Original = current; s.LastWritten = adj; s.AppliedAlpha = alpha; s.Has = True
            return adj
        if abs(alpha - s.AppliedAlpha) > EPS:
            adj = s.Original * alpha; write(adj)
            s.LastWritten = adj; s.AppliedAlpha = alpha
            return adj
        if abs(current - s.LastWritten) < EPS:
            return current
        s.Original = current
        adj = current * alpha; write(adj); s.LastWritten = adj
        return adj
    def track_gradient(self, k, cur, alpha, write):
        s = self.slot(k)
        game_changed = s.Has and not same_alphas(cur, s.LastAlphas)
        alpha_changed = s.Has and abs(alpha - s.AppliedAlpha) > EPS
        if s.Has and not alpha_changed and not game_changed:
            return
        base = list(cur) if (not s.Has or game_changed) else list(s.OriginalAlphas)
        applied = [min(1.0, max(0.0, x * alpha)) for x in base]
        s.WriteAlphas = write
        write(applied)
        s.OriginalAlphas = base; s.LastAlphas = applied; s.AppliedAlpha = alpha; s.Has = True
    def restore(self):
        for s in self.slots.values():
            if not s.Has: continue
            if s.Write: s.Write(s.Original)
            if s.WriteAlphas and s.OriginalAlphas: s.WriteAlphas(s.OriginalAlphas)
        self.slots.clear()
        for r, v in self.rings.items(): r.enabled = v
        self.rings.clear()
        for t, m in self.scales.items(): t.scale /= m
        self.scales.clear()

def same_alphas(a, b):
    if a is None or b is None or len(a) != len(b): return False
    return all(abs(x - y) < EPS for x, y in zip(a, b))

# B1 原 Track 五场景（回归）
w = World(); cur = 1.0; writes = []
for _ in range(5): cur = w.track("c", cur, 0.5, lambda v: writes.append(v))
check("model: constant color no accumulation", writes == [0.5], str(writes))
w = World(); writes = []
for gv in [1.0, 0.8, 0.6, 0.9]: w.track("c", gv, 0.5, lambda v: writes.append(v))
check("model: rainbow follows game", writes == [0.5, 0.4, 0.3, 0.45], str(writes))
w = World(); cur = 1.0; writes = []
for _ in range(3): cur = w.track("c", cur, 0.5, lambda v: writes.append(v))
cur = w.track("c", cur, 0.25, lambda v: writes.append(v))
check("model: alpha change rebase", abs(writes[-1] - 0.25) < EPS, str(writes))

# B2 新增：关闭后还原（核心修复）
w = World(); sprite = {"color": 1.0}
def sprite_write(v): sprite["color"] = v
for _ in range(4): w.track("ball", sprite["color"], 0.4, sprite_write)
check("model: dimmed before off", abs(sprite["color"] - 0.4) < EPS, str(sprite))
w.restore()
check("model: restore color on OFF", abs(sprite["color"] - 1.0) < EPS, str(sprite))

# B3 新增：倍率变化后再关闭，不能被旧倍率污染
w = World(); sprite = {"color": 1.0}
for _ in range(3): w.track("ball", sprite["color"], 0.3, lambda v: sprite.update(color=v))
w.track("ball", sprite["color"], 0.7, lambda v: sprite.update(color=v))
w.restore()
check("model: restore after alpha change", abs(sprite["color"] - 1.0) < EPS, str(sprite))

# B4 新增：彩虹球中途换色后关闭，还原到最新游戏基准
w = World(); sprite = {"color": 1.0}
w.track("ball", 1.0, 0.5, lambda v: sprite.update(color=v))
w.track("ball", 0.8, 0.5, lambda v: sprite.update(color=v))
w.restore()
check("model: restore to latest game base", abs(sprite["color"] - 0.8) < EPS, str(sprite))

# B5 新增：球环与球大小还原
class Obj:
    pass
w = World(); ring = Obj(); ring.enabled = True; planet = Obj(); planet.scale = 1.0
w.rings[ring] = ring.enabled
ring.enabled = False
w.scales[planet] = 1.5
planet.scale *= 1.5
check("model: ring hidden + ball scaled", ring.enabled is False and abs(planet.scale - 1.5) < EPS)
w.restore()
check("model: ring + scale restored", ring.enabled is True and abs(planet.scale - 1.0) < EPS,
      str((ring.enabled, planet.scale)))

# B6 新增：渐变 alpha 双记录 + 还原
w = World(); grad = {"a": [0.4, 0.0]}
def grad_write(v): grad["a"] = list(v)
w.track_gradient("trail", grad["a"], 0.5, grad_write)
check("model: gradient first apply", abs(grad["a"][0] - 0.2) < EPS, str(grad))
for _ in range(4): w.track_gradient("trail", grad["a"], 0.5, grad_write)
check("model: gradient no accumulation", abs(grad["a"][0] - 0.2) < EPS, str(grad))
w.track_gradient("trail", [0.4, 0.0], 0.25, grad_write)  # 游戏重建
check("model: gradient follows rebuild", abs(grad["a"][0] - 0.1) < EPS, str(grad))
w.restore()
check("model: gradient restored", abs(grad["a"][0] - 0.4) < EPS, str(grad))

# B7 新增：多通道组合，关一个不影响另一个
w = World(); ball = {"color": 1.0}; trail = {"a": [0.4, 0.0]}
w.track("ball", 1.0, 0.5, lambda v: ball.update(color=v))
w.track_gradient("trail", trail["a"], 0.5, lambda v: trail.update(a=list(v)))
# 模拟「只关球透明度」：把 ball 槽单独还原（Configure 触发全量 Restore 后 trail 会在下帧重新接管）
w.restore()
w.track_gradient("trail", trail["a"], 0.5, lambda v: trail.update(a=list(v)))
check("model: multi-channel isolated", abs(ball["color"] - 1.0) < EPS and abs(trail["a"][0] - 0.2) < EPS,
      str((ball, trail)))

print("\n=== %d failures ===" % len(fails))
if fails:
    print("FAILURES:", ", ".join(fails))
    sys.exit(1)
print("ALL PASS")
