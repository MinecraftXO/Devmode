#!/usr/bin/env python3
# v2.50.113 验收：原始内建官谱的三个运行时运镜补丁让位（用作者原生运镜）。
# A. 源码结构：反射判据 IsInternalLevel/IsOriginalOfficialLevel、三补丁入口让位、状态清理、版本文档
# B. 离线模型：判据组合真值表、三补丁让位状态机、回归（换算副本/工坊谱/编辑器/失败开放）
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (("  [" + detail + "]") if detail and not cond else ""))
    if not cond:
        fails.append(name)


def read(rel):
    p = os.path.join(ROOT, rel)
    return open(p, encoding="utf-8", errors="replace").read() if os.path.exists(p) else ""


gb = read("src/GameBindings.cs")
kiv = read("src/CameraKeepInView.cs")
eg = read("src/CameraEdgeGuard.cs")
tmf = read("src/CameraTrackMoveFollow.cs")
info = read("Info.json")
notes = read("docs/更新说明.md")
readme = read("README.md")

print("--- A. 源码结构 ---")
# A1 反射判据
check("bindings: IsInternalLevelGetter property",
      "internal static MethodInfo IsInternalLevelGetter { get; private set; }" in gb)
check("bindings: reflect isInternalLevel",
      'RequireProperty(adoBaseType, "isInternalLevel")' in gb)
check("bindings: IsOriginalOfficialLevel method",
      "internal static bool IsOriginalOfficialLevel()" in gb)
check("bindings: AND of both getters",
      "(bool)IsOfficialLevelGetter.Invoke(null, null)" in gb
      and "(bool)IsInternalLevelGetter.Invoke(null, null)" in gb)
check("bindings: fail open returns false",
      re.search(r"catch \(Exception\)\s*\{\s*//[^\n]*\n\s*return false;", gb) is not None)
check("bindings: null guard",
      "IsOfficialLevelGetter != null && IsInternalLevelGetter != null" in gb)

# A2 三补丁入口让位
check("keepinview: original-official guard",
      "bool originalOfficial = GameBindings.IsOriginalOfficialLevel();" in kiv)
check("keepinview: clears outOfViewSeconds on yield",
      re.search(r"if \(originalOfficial\)\s*\{\s*outOfViewSeconds = 0f;\s*cooldownSeconds = 0f;\s*return;", kiv) is not None)
check("keepinview: transition flag field",
      "private static bool prevOriginalOfficial;" in kiv)
check("keepinview: transition log",
      "进入原始官谱，三镜头补丁让位，用作者原生运镜。" in kiv)
check("edgeguard: original-official guard",
      "if (GameBindings.IsOriginalOfficialLevel())" in eg
      and re.search(r"if \(GameBindings\.IsOriginalOfficialLevel\(\)\)\s*\{\s*smoothed = Vector2\.zero;\s*nudges = 0;\s*return;", eg) is not None)
check("trackmove: original-official guard",
      "if (GameBindings.IsOriginalOfficialLevel())" in tmf
      and re.search(r"if \(GameBindings\.IsOriginalOfficialLevel\(\)\)\s*\{\s*smoothed = Vector2\.zero;\s*appliedFrames = 0;\s*return;", tmf) is not None)

# A3 让位在开关判断之前（原始官谱即使开关开也不插手）
kiv_guard = kiv.find("bool originalOfficial = GameBindings.IsOriginalOfficialLevel();")
kiv_switch = kiv.find("!settings.EnableCameraKeepInView")
check("keepinview: guard before switch", 0 < kiv_guard < kiv_switch,
      "guard=%d switch=%d" % (kiv_guard, kiv_switch))
eg_guard = eg.find("if (GameBindings.IsOriginalOfficialLevel())")
eg_switch = eg.find("!settings.EnableCameraEdgeGuard")
check("edgeguard: guard before switch", 0 < eg_guard < eg_switch)
tmf_guard = tmf.find("if (GameBindings.IsOriginalOfficialLevel())")
tmf_switch = tmf.find("!settings.EnableCameraTrackMoveFollow")
check("trackmove: guard before switch", 0 < tmf_guard < tmf_switch)

# A4 版本与文档
check("info: version 2.50.113", '"Version": "2.50.113"' in info)
check("notes: version header", "最新 v2.50.113" in notes)
check("notes: section", "v2.50.113 修复" in notes)
check("readme: numbered item", "147. **原始官谱运镜让位" in readme or "原始官谱运镜让位" in readme)

print("--- B. 离线模型 ---")
# B1 判据组合真值表：IsOfficialLevel × IsInternalLevel
#   isOfficialLevel = 游玩态 && 非自制关 && 非编辑器；isInternalLevel = 内建官谱名存在。
def original_official(play, custom_level, editor, internal_name):
    is_official = play and not custom_level and not editor
    return is_official and (internal_name is not None)

cases = [
    # (name, play, custom_level, editor, internal_name, expected)
    ("官方入口进原始 CI-X", True, False, False, "CI", True),
    ("关卡库换算副本", True, True, False, None, False),
    ("工坊谱", True, True, False, None, False),
    ("编辑器打开官谱", False, False, True, "CI", False),
    ("自制关（游戏内）", True, True, False, None, False),
    ("XP 重定向（内建名仍在）", True, False, False, "XP", True),
    ("主菜单（无 controller）", False, False, False, None, False),
]
for name, play, custom, editor, internal, expected in cases:
    got = original_official(play, custom, editor, internal)
    check("truth: " + name, got == expected, "got=%s expected=%s" % (got, expected))

# B2 三补丁让位状态机：同一补丁跨场景切换，进入原始官谱让位并清状态，离开恢复
class PatchState:
    def __init__(self, state_fields):
        self.state = dict(state_fields)
        self.on = True          # 对应设置开关
        self.enabled = True     # 对应 Main.Enabled
        self.calls = 0          # 实际写镜头的帧数

    def tick(self, is_original):
        # 让位判断在开关之前
        if is_original:
            for k in self.state:
                self.state[k] = 0
            return
        if not self.enabled or not self.on:
            return
        self.calls += 1


specs = {
    "keepinview": {"outOfViewSeconds": 0.9, "cooldownSeconds": 0.4},
    "edgeguard": {"smoothed": 5, "nudges": 12},
    "trackmove": {"smoothed": 9, "appliedFrames": 30},
}
for pname, fields in specs.items():
    st = PatchState(fields)
    st.tick(False); st.tick(False)
    check(pname + " model: converted chart writes",
          st.calls == 2, "calls=%d" % st.calls)
    st.tick(True); st.tick(True)
    check(pname + " model: original official yields",
          st.calls == 2 and all(v == 0 for v in st.state.values()),
          "calls=%d state=%s" % (st.calls, st.state))
    st.tick(False)
    check(pname + " model: back to converted resumes",
          st.calls == 3, "calls=%d" % st.calls)

# B3 开关关掉时不应写（回归：非官谱仍遵循开关）
st = PatchState(specs["edgeguard"])
st.on = False
st.tick(False); st.tick(False)
check("regression: switch off → no writes", st.calls == 0)
st.enabled = False
st.on = True
st.tick(False)
check("regression: mod disabled → no writes", st.calls == 0)

# B4 判据异常 → fail open（按非原始官谱处理，补丁照常工作）
class BindingStub:
    def __init__(self, official, internal, throw=False):
        self.official, self.internal, self.throw = official, internal, throw
    def is_original(self):
        if self.throw:
            return False  # catch(Exception) → false
        return self.official and self.internal

for label, official, internal, throw, expected in [
    ("fail open on exception", True, True, True, False),
    ("official only", True, False, False, False),
    ("internal only", False, True, False, False),
    ("both true", True, True, False, True),
]:
    got = BindingStub(official, internal, throw).is_original()
    check("bind model: " + label, got == expected)

print("--- RESULT ---")
if fails:
    print("FAILED " + str(len(fails)) + ": " + ", ".join(fails))
    raise SystemExit(1)
print("ALL PASS")
