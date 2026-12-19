# -*- coding: utf-8 -*-
"""v2.50.89 校验：帧率从「每帧强写」改成「接管 + 让位」。

断言分六组：写入时机（只在 dirty 时写、旧的无条件写法必须消失）、让位判据与阈值、
重新接管、Restore 的归属判断、面板联动、版本与产物 / 文档。
顺序类断言一律用 index 比较。
"""
import hashlib
import io
import os
import sys
import zipfile

ROOT = os.getcwd()
PASS = 0
FAIL = []


def read(path):
    with io.open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


def check(name, cond):
    global PASS
    if cond:
        PASS += 1
    else:
        FAIL.append(name)


def between(text, start, end):
    a = text.find(start)
    if a < 0:
        return ""
    b = text.find(end, a + len(start))
    if b < 0:
        return text[a + len(start):]
    return text[a + len(start):b]


src = read(os.path.join("src", "FrameRateOverride.cs"))
main_src = read(os.path.join("src", "Main.cs"))
island = read(os.path.join("src", "IslandManager.cs"))
info = read("Info.json")
readme = read("README.md")
note = read(os.path.join("dist", "devmode", "更新说明.md"))

update = between(src, "internal void Update(Settings settings)", "internal void Restore()")
restore = between(src, "internal void Restore()", "}\n}")

# ---------- 1. 写入时机 ----------
check("写入：先算 dirty，再决定写（存在 if (!dirty) 提前返回）",
      "bool dirty = Application.targetFrameRate != desiredTarget" in update
      and "if (!dirty)" in update)
check("写入：赋值语句只有一处（不再既盲写又补写）",
      update.count("Application.targetFrameRate = desiredTarget;") == 1
      and update.count("QualitySettings.vSyncCount = desiredVsync;") == 1)
check("写入：赋值在 dirty 判断之后（顺序断言）",
      -1 < update.find("bool dirty") < update.find("Application.targetFrameRate = desiredTarget;"))
check("写入：旧的无条件写法已消失（否定断言）",
      "Application.targetFrameRate = settings.TargetFrameRate" not in src
      and "QualitySettings.vSyncCount = settings.DisableVSync ? 0 : originalVsync;" not in src)

# ---------- 2. 让位 ----------
check("让位：阈值常量为 3 帧", "ContestedFramesBeforeYield = 3;" in src)
check("让位：连续帧计数只在 dirty 时累加、一致时归零",
      "contestedFrames++;" in update and "contestedFrames = 0;" in update)
check("让位：超过阈值即置 yielded 并立即 return（不再写）",
      -1 < update.find("if (contestedFrames > ContestedFramesBeforeYield)")
      < update.find("yielded = true;") < update.find("return;", update.find("yielded = true;")))
check("让位：让位后每帧直接返回，不再尝试写",
      "if (yielded)\n                return;" in update)
check("让位：日志写明当前值与期望值（可诊断）",
      "外部接管" in update and "desiredTarget" in between(update, "Main.LogDev(", ");"))

# ---------- 3. 重新接管 ----------
check("重接管：想要的值变化时清掉 yielded 与计数",
      -1 < update.find("if (target != desiredTarget || vsync != desiredVsync)")
      < update.find("yielded = false;") < update.find("if (yielded)"))
check("重接管：判定用的是「设置算出来的值」，不是当前实际值",
      "int target = settings.TargetFrameRate <= 0 ? 1000 : settings.TargetFrameRate;" in update)

# ---------- 4. Restore 的归属判断 ----------
check("还原：只在「当前值仍是我们写的」时才写回（有 owned 判据）",
      "bool owned = !yielded" in restore and "if (!owned)" in restore)
check("还原：写回发生在 owned 判断之后（顺序断言）",
      -1 < restore.find("if (!owned)") < restore.find("QualitySettings.vSyncCount = originalVsync;"))
check("还原：清掉全部内部状态（下次进入按新值重新接管）",
      all(k in restore for k in ["yielded = false;", "writtenTarget = int.MinValue;",
                                 "writtenVsync = int.MinValue;", "desiredTarget = int.MinValue;"]))
check("还原：未接管过就直接返回（开关本就关着时零副作用）",
      restore.find("if (!captured)") > -1 and restore.find("if (!captured)") < restore.find("bool owned"))
check("只读暴露：Yielded 供面板显示（无 setter）",
      "internal bool Yielded" in src and "get { return yielded; }" in src
      and "set {" not in between(src, "internal bool Yielded", "internal void Update"))

# ---------- 5. 面板联动 ----------
check("面板：提示会随让位状态变化", "frameRateOverride != null && frameRateOverride.Yielded" in main_src)
check("面板：让位文案写明「本项暂不生效 / 可重新接管」",
      "已被外部帧率设置接管" in main_src and "重新接管" in main_src)

# ---------- 6. 不回退 ----------
check("不回退：v2.50.88 面板不透明仍在", "FillPanel(new Rect(0f, 0f, LeftPanelWidth" in island)
check("不回退：v2.50.88 编辑期收起文案仍在", "HideMapLabels" in island and "RestoreMapLabels" in island)
check("不回退：v2.50.87 判定提示让位仍在", "internal bool IsEditorActive" in island)
check("不回退：帧率开关与滑块仍在面板上",
      "解除帧率限制" in main_src and "关闭 VSync" in main_src and "目标帧率" in main_src)

# ---------- 7. 版本与产物 ----------
check("版本：Info.json 已是 2.50.89", '"Version": "2.50.89"' in info)
dll = os.path.join(ROOT, "dist", "devmode", "devmode.dll")
zp = os.path.join(ROOT, "dist", "devmode-2.50.89-update.zip")
check("产物：dll 存在且体积为 415744", os.path.exists(dll) and os.path.getsize(dll) == 415744)
check("产物：zip 存在且体积为 362491", os.path.exists(zp) and os.path.getsize(zp) == 362491)
if os.path.exists(zp):
    with zipfile.ZipFile(zp) as z:
        names = z.namelist()
        check("产物：zip 仍是六件", len(names) == 6)
        inner = {n: z.read(n) for n in names}
    sha = lambda b: hashlib.sha256(b).hexdigest()
    game = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode"
    same = True
    for name in ["devmode.dll", "Info.json", "LICENSE", "NOTICE", "README.md", "更新说明.md"]:
        a = open(os.path.join(ROOT, "dist", "devmode", name), "rb").read()
        b = inner.get(name, b"")
        c = open(os.path.join(game, name), "rb").read() if os.path.exists(os.path.join(game, name)) else b""
        if not (sha(a) == sha(b) == sha(c)):
            same = False
    check("产物：zip / dist / 游戏目录 六件哈希全等", same)
    check("产物：dll 的 SHA256 前缀为 8ff25d35",
          sha(open(dll, "rb").read()).startswith("8ff25d35"))

# ---------- 8. 文档 ----------
check("文档：README 已有第 123 条", "123. **每帧无条件强写全局设置" in readme)
check("文档：更新说明标题已升到 2.50.89", note.startswith("# devmode 更新说明（最新 v2.50.89）"))
check("文档：更新说明写清 3 帧阈值的作用", "连续 3 帧" in note and "一次性重设" in note)
check("文档：更新说明写了「不用重新换算」", "不用重新换算" in note)

# ---------- 9. 交付报告 ----------
report_path = os.path.join(ROOT, "交付报告-v2.50.89.md")
check("报告：已改名为 v2.50.89", os.path.exists(report_path))
if os.path.exists(report_path):
    report = read("交付报告-v2.50.89.md")
    check("报告：0 节标题带本版版本号",
          "## 0. " in report and "（v2.50.89）" in report)
    check("报告：产物表写下 zip 的 SHA256 前缀", "501005ddeebe8765" in report)
    check("报告：第 6 节条目数已抬到 123", "（**123 条**）" in report)
    check("报告：校验表已收录 _verify2589.py", "_verify2589.py" in report)
    check("报告：0/A/B/C/D 五节齐全且最旧的 v2.50.84 已移出窗口",
          all(("## %s. " % k) in report for k in ["0", "A", "B", "C", "D"])
          and "（v2.50.84）" not in report.split("## 1. 主线一")[0])

print("PASS %d / %d" % (PASS, PASS + len(FAIL)))
for name in FAIL:
    print("FAIL:", name)
sys.exit(0 if not FAIL else 1)
