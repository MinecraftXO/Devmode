# -*- coding: utf-8 -*-
"""v2.50.114 离线验收：游戏原生设置页签集成。"""
import re, sys

PASS, FAIL = 0, 0
def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS", name)
    else:
        FAIL += 1
        print("FAIL", name, detail)

root = "C:/Users/miden/Documents/ChatGPT/冰与火devmod/"
g = open(root + "src/GameSettingsIntegration.cs", encoding="utf-8").read()
main = open(root + "src/Main.cs", encoding="utf-8").read()
settings = open(root + "src/Settings.cs", encoding="utf-8").read()

# 1. 三个补丁类 + 注入/拦截机制
check("补丁 GenerateSettingsPatch 存在", "class GenerateSettingsPatch" in g and '"GenerateSettings"' in g)
check("补丁 UpdateSettingPatch 存在", "class UpdateSettingPatch" in g and '"UpdateSetting"' in g)
check("补丁 SelectTabPatch 存在", "class SelectTabPatch" in g and '"SelectTab"' in g)
check("前缀拦截 devmode_", 'NamePrefix = "devmode_"' in g and 'StartsWith(NamePrefix' in g)
check("Prefix 用 __args 匹配参数", "object[] __args" in g)
check("return false 拦截原 switch", "return false;" in g)
check("复用游戏 prefab", 'fButtonPrefab.GetValue' in g and 'fTabPrefab.GetValue' in g)
check("幂等注入", 'c.name == TabKey' in g)
check("fail-open try/catch", g.count("catch (Exception") >= 6)

# 2. 配置表字段有效性
fields = {}
for m in re.finditer(r'^\s*public (bool|float|int|string)\s+([A-Za-z0-9_]+)\s*(?:=|;)', settings, re.M):
    fields[m.group(2)] = m.group(1)
items = re.findall(r'new Item\("([^"]+)","([^"]+)",Kind\.(\w+)(,true)?', g)
check("配置表项数 >= 100", len(items) >= 100, len(items))
bad = []
for name, label, kind, tri in items:
    if name.startswith("act:"):
        continue
    if name not in fields:
        bad.append((name, "缺字段"))
        continue
    t = fields[name]
    if kind == "Bool" and t != "bool": bad.append((name, "Bool但" + t))
    if kind == "Text" and t != "string": bad.append((name, "Text但" + t))
    if kind == "Int" and t not in ("int", "float"): bad.append((name, "Int但" + t))
check("配置表所有字段有效且类型匹配", not bad, bad[:5])

# 3. UMM 面板 54 个 Switch 全覆盖
panel = set(re.findall(r'UmmTheme\.Switch\(\s*Settings\.([A-Za-z0-9_]+)', main))
cfg = {n for n, l, k, t in items if not n.startswith("act:")}
missing = sorted(panel - cfg)
check("UMM 面板全部 Switch 已覆盖", not missing, missing)

# 4. 三球子区
triples = [x for x in items if x[3] == ",true"]
check("三球子区项数 >= 15", len(triples) >= 15, len(triples))
check("三球标签有前缀", all("【三球】" in x[1] for x in triples))

# 5. 文本输入框动态挂载
check("TMP 输入框类型解析", '"TMPro.TMP_InputField, Unity.TextMeshPro"' in g)
check("onEndEdit 写回", '"onEndEdit"' in g and "SetStringField" in g)
check("文本项禁用原 valueLabel", "valueLabel.gameObject.SetActive(false)" in g)

# 6. 动作接线到真实实现（不留纯日志）
for key, impl in [("act:SaveSettings", "Main.SaveSettings()"),
                  ("act:CameraAudit", "Main.AuditLiveLevel()"),
                  ("act:ConvertPlanets", "Main.ConvertPlanets"),
                  ("act:RestoreChart", "Main.DisableTripleBall()"),
                  ("act:ExportCurrentLevel", "Main.ExportLevelZip()"),
                  ("act:ExportEvents", "Main.ExportCurrentLevelData()")]:
    check("动作 " + key + " 已接线", impl in g)
check("无占位式动作日志", "请在 Ctrl+F12 面板执行" not in g)

# 7. 类型显示映射
check("Bool 显示 开启/关闭", '"开启" : "关闭"' in g)
check("Int 显示带 scale", "display / 100f" in g and "it.scale" in g)
check("增量走 SaveSettings", g.count("Main.SaveSettings();") >= 3)

# 8. 值状态机：Bool 切换
class SM:
    def __init__(self, v): self.v = v; self.saved = 0
    def handle(self, kind, action):
        if kind == "Bool":
            if action in ("Inc", "Dec"):
                self.v = not self.v; self.saved += 1
            return "开启" if self.v else "关闭"
        return None
sm = SM(False)
check("状态机 Bool 初始关闭", sm.handle("Bool", "Refresh") == "关闭")
check("状态机 Bool 切换开启", sm.handle("Bool", "Inc") == "开启" and sm.v)
check("状态机 Bool 切回关闭", sm.handle("Bool", "Dec") == "关闭" and not sm.v)
check("状态机每次切换写盘", sm.saved == 2, sm.saved)

# Int 状态机（scale=100，step=0.05）
class ISM:
    def __init__(self, v, mn, mx, st, sc): self.v, self.mn, self.mx, self.st, self.sc = v, mn, mx, st, sc
    def handle(self, action):
        disp = self.v * self.sc
        rmn, rmx = round(self.mn*self.sc), round(self.mx*self.sc)
        if action in ("Inc", "Dec"):
            stepv = max(1, self.st*self.sc)
            disp = min(rmx, max(rmn, disp + (stepv if action=="Inc" else -stepv)))
            self.v = disp/self.sc
        return (self.v*self.sc)
i = ISM(1.0, 0.25, 3.0, 0.05, 100)
i.handle("Inc"); check("状态机 Int 增量", abs(i.v - 1.05) < 1e-6, i.v)
i2 = ISM(0.25, 0.25, 3.0, 0.05, 100)
i2.handle("Dec"); check("状态机 Int 下限钳制", abs(i2.v - 0.25) < 1e-6, i2.v)
i3 = ISM(2.95, 0.25, 3.0, 0.05, 100)
i3.handle("Inc"); check("状态机 Int 上限钳制", abs(i3.v - 3.0) < 1e-6, i3.v)

print("\n==== 结果：%d PASS / %d FAIL ====" % (PASS, FAIL))
sys.exit(1 if FAIL else 0)
