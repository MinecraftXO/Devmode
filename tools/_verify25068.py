# -*- coding: utf-8 -*-
"""v2.50.68 静态校验：快捷键重排（F9 场景管理器 / F8 取消雾化 / 删掉 F10 管理界面）。

只读源码 / Info.json，不改任何文件。全部 PASS 才认为可以构建。
"""
import io
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))


def read(rel):
    with io.open(os.path.join(ROOT, rel), "r", encoding="utf-8") as fh:
        return fh.read()


# ---------- 1. 版本号 ----------
info = json.loads(read("Info.json"))
check("Info.json Version == 2.50.68", info.get("Version") == "2.50.68",
      "实际=" + str(info.get("Version")))

# ---------- 2. UmmSceneExplorer：F9 开关场景管理器 / F8 取消雾化 ----------
explorer = read("src/UmmSceneExplorer.cs")
check("场景管理器开关键 = F9", "Input.GetKeyDown(KeyCode.F9)) SetVisible(!visible);" in explorer)
check("取消雾化键 = F8", "Input.GetKeyDown(KeyCode.F8)) ToggleFog();" in explorer)
check("不再有 F10 开关键", "KeyCode.F10" not in explorer)
check("不再有 F9 雾效键", "KeyCode.F9)) ToggleFog();" not in explorer)
check("标题文案「场景管理器（F9 开关）」", '"场景管理器（F9 开关）"' in explorer)
check("标题文案不再写 F10", "场景管理器（F10 开关）" not in explorer)
check("关闭提示写 F9", "按 F9 或 Esc 关闭窗口并继续" in explorer)
check("雾效提示写 F8", "F8：隐藏/恢复当前场景雾效" in explorer)

# ---------- 3. GlobalManagerOverlay 已彻底删除 ----------
check("GlobalManagerOverlay.cs 文件已删除",
      not os.path.exists(os.path.join(ROOT, "src", "GlobalManagerOverlay.cs")))

main_src = read("src/Main.cs")
check("Main 不再声明 globalManagerOverlay 字段",
      "private static GlobalManagerOverlay globalManagerOverlay;" not in main_src)
check("Main 不再 AddComponent<GlobalManagerOverlay>",
      "AddComponent<GlobalManagerOverlay>" not in main_src)
check("Main 不再引用 globalManagerOverlay.IsOpen",
      "globalManagerOverlay.IsOpen" not in main_src)
check("Main 不再引用 globalManagerOverlay 变量",
      "globalManagerOverlay" not in main_src)
check("DrawGlobalManagerContent 方法已删除",
      "DrawGlobalManagerContent" not in main_src)
check("不再有「全局快捷键：F10」文案",
      "全局快捷键：F10" not in main_src)

# 全工程不再有任何 GlobalManagerOverlay / devmode 管理界面 残留
stale = []
for base, _dirs, files in os.walk(os.path.join(ROOT, "src")):
    for name in files:
        if not name.endswith(".cs"):
            continue
        path = os.path.join(base, name)
        with io.open(path, "r", encoding="utf-8") as fh:
            text = fh.read()
        for token in ["GlobalManagerOverlay", "DrawGlobalManagerContent", "devmode 管理界面", "KeyCode.F10"]:
            if token in text:
                stale.append(name + ":" + token)
check("src 内无任何残留引用", not stale, "；".join(stale))

# ---------- 4. 注释更新 ----------
patches = read("src/Patches.cs")
check("Patches 注释改指 F9 场景管理器窗口",
      "F9 场景管理器窗口" in patches and "F10 场景资源窗口" not in patches)

# ---------- 5. 构建契约：仍被引用的东西没被误删 ----------
check("ExportCurrentSceneResources 仍有 UMM 面板入口",
      "officialEditor.ExportCurrentSceneResources();" in main_src)
check("SceneDecorationManager 仍在（其余入口可能有引用）",
      os.path.exists(os.path.join(ROOT, "src", "SceneDecorationManager.cs")))

# ---------- 输出 ----------
failed = [c for c in CHECKS if not c[1]]
for name, ok, detail in CHECKS:
    print(("PASS  " if ok else "FAIL  ") + name + (("  [" + detail + "]") if detail else ""))
print("")
print("合计：" + str(len(CHECKS) - len(failed)) + "/" + str(len(CHECKS)) + " PASS")
sys.exit(1 if failed else 0)
