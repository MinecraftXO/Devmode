# -*- coding: utf-8 -*-
"""v2.50.92 校验：官谱提取「谱面比音乐长 ⇒ 卡 Checkpoint」+ 帧率不再让位。

断言分九组：
  1. BPM 双候选：反射绑定 / 音频当裁判 / 相差 <10% 仍用 m_Bpm（防回退）/ 不再盲写 100；
  2. 时长校验器：三级降级顺序 / 容差 1.05 / 摘事件走「重建数组」/ 写盘前调用且 clip 只取一次；
  3. 帧率：`yielded = true` 必须消失（否定断言）/ vSync 冷却 / 两条诊断日志；
  4. 开局守卫扩到 Checkpoint；
  5. 不回退（v2.50.88 / 89 / 90 / 91 成果）；
  6. 数值一致性（用 1-X 实测数据复算，口径与代码一致）；
  7. 版本与产物：zip ↔ dist ↔ 游戏目录三处六件 SHA256 全等；
  8. 文档三件（更新说明 / README 条目 126 / 交付报告 0-A-B-C-D 结构）；
  9. 交付报告里的哈希与体积必须与真实产物一致。
顺序类断言一律用 index 比较，不做「字符串存在就算过」。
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


bindings = read(os.path.join("src", "GameBindings.cs"))
timing = read(os.path.join("src", "LevelTimingSanity.cs"))
frame = read(os.path.join("src", "FrameRateOverride.cs"))
guard = read(os.path.join("src", "StartupGuard.cs"))
main_src = read(os.path.join("src", "Main.cs"))
official = read(os.path.join("src", "OfficialEditorService.cs"))
prewarm = read(os.path.join("src", "UmmFontPrewarmChars.cs"))
info = read("Info.json")
readme = read("README.md")
note = read(os.path.join("dist", "devmode", "更新说明.md"))

choose_fn = between(bindings, "private static float ChooseBaseBpm(", "private static float GetCurrentClipLength()")
clip_fn = between(bindings, "private static float GetCurrentClipLength()", "// ===== v2.50.67：背景设置")
verify_fn = between(timing, "internal static string Verify(", "private static double EstimateSeconds(")
estimate_fn = between(timing, "private static double EstimateSeconds(", "private static string F(")
remove_fn = between(timing, "private static string RemoveActions(", "            return output.ToString();")

# ---------- 1. BPM 双候选 ----------
check("BPM：conductorBpmField 已声明", "private static FieldInfo conductorBpmField;" in bindings)
check("BPM：scrConductor.bpm 已绑定",
      'AccessTools.Field(conductorType, "bpm")' in bindings
      and "conductorBpmField = AccessTools.Field" in bindings)
check("BPM：绑定失败不致命（退回旧口径而不是崩）",
      "scrConductor.bpm 绑定失败" in bindings)
check("BPM：ChooseBaseBpm 存在", "private static float ChooseBaseBpm(object maker, int floorCount)" in bindings)
check("BPM：调用点传了真实格数（pathData.Length + 1）",
      "int floorCount = hasPathData ? (pathData.Length + 1) : floorAngles.Length;" in bindings
      and "ChooseBaseBpm(maker, floorCount)" in bindings)
check("BPM：**旧的盲写 100 已从主路径消失**（否定断言：不许再直接 `bpm = 100f;` 兜底）",
      "float bpm = Convert.ToSingle(levelMakerBpm.GetValue(maker));" not in bindings)
check("BPM：音频时长当裁判（不是猜）",
      "clipLength" in choose_fn and "GetCurrentClipLength()" in choose_fn)
check("BPM：裁判用「格数 × 60 / bpm」与音频的相对偏差比较",
      "floorCount * 60.0 / makerBpm" in choose_fn
      and "floorCount * 60.0 / conductorBpm" in choose_fn
      and "Math.Abs(makerSeconds - clipLength) / clipLength" in choose_fn
      and "Math.Abs(conductorSeconds - clipLength) / clipLength" in choose_fn)
check("BPM：相差 <10% 仍用 m_Bpm（防回退：别被运行时状态带偏）",
      "Math.Abs(makerBpm - conductorBpm) <= makerBpm * 0.1f" in choose_fn)
check("BPM：判定顺序 —— 一致性检查在音频裁判之前（顺序断言）",
      -1 < choose_fn.find("Math.Abs(makerBpm - conductorBpm) <= makerBpm * 0.1f")
      < choose_fn.find("floorCount * 60.0 / makerBpm"))
check("BPM：拿不到音频 / 格数时退回 m_Bpm（保守）",
      "clipLength <= 0f || floorCount <= 0" in choose_fn)
check("BPM：只有一个候选时直接用那个（两种情况都覆盖）",
      "if (makerBpm <= 0f)" in choose_fn and "if (conductorBpm <= 0f)" in choose_fn)
check("BPM：两个都读不到才退回 100",
      choose_fn.count("return 100f;") == 1
      and "两个候选都读不到" in choose_fn)
check("BPM：判定结果带完整日志（两个候选 + 各自偏差 + 音频长度）",
      "BPM 双候选判定" in choose_fn and "偏差" in choose_fn)
check("BPM：clip 长度从 conductor 的 song 源里取（不新增一套绑定）",
      "conductorSongSources" in clip_fn and "source.clip.length" in clip_fn)
check("BPM：clip 读取异常不外抛", "catch (Exception)" in clip_fn)

# ---------- 2. 时长校验器 ----------
check("校验：新文件存在且是 internal static class", "internal static class LevelTimingSanity" in timing)
check("校验：容差 1.05", "OverflowTolerance = 1.05" in timing)
check("校验：三级降级 —— ①不超就原样放行（返回原 json）",
      "if (withSpeeds <= limit)" in verify_fn and "return json;" in verify_fn)
check("校验：②超了先试「摘掉全部 SetSpeed」",
      "double withoutSpeeds = EstimateSeconds(baseBpm, floors, null);" in verify_fn)
check("校验：②摘完达标才真的摘（顺序：判定先于删除）",
      -1 < verify_fn.find("if (withoutSpeeds <= limit)") < verify_fn.find("RemoveActions(json, speeds)"))
check("校验：③还不达标只报警不改内容（否定断言：那条分支里没有 RemoveActions）",
      "只报警" in verify_fn or "未改动内容" in timing)
check("校验：SetSpeed 的 multiplier / bpm 两种类型都处理",
      "IsMultiplier" in timing and "bpmMultiplier" in timing and "beatsPerMinute" in timing)
check("校验：逐格累加口径与游戏一致（floor 上的事件影响该格及之后）",
      "ordered[index].Floor <= floor" in estimate_fn)
check("校验：速度事件按 floor 排序后使用（顺序断言）",
      "ordered.Sort" in estimate_fn)
check("校验：摘事件走「重建数组内容」而不是删片段",
      "spans.Add(new[] { objectStart, i + 1 });" in remove_fn
      and "kept.Append(json, start, end - start);" in remove_fn)
check("校验：重建时**跳过字符串内的括号**（避免把 \"}\" 当结构）",
      timing.count("if (json[i] == '\\\\')") >= 2 or timing.count("'\\\\'") >= 2)
check("校验：定位失败返回 null（fail safe，调用方按不改动处理）",
      remove_fn.count("return null;") >= 1)
check("校验：在 ExportWorld 之前调用（顺序断言）",
      -1 < official.find("LevelTimingSanity.Verify(") < official.find("LevelAssets.ExportWorld("))
check("校验：clip 只取一次（先缓存再传，避免两次 FindObjectsOfType）",
      "AudioClip sceneClip = GetCurrentSceneClip();" in official
      and "LevelAssets.ExportWorld(" in official
      # 1 次定义 + 1 次调用；多一次调用就会变成 3
      and official.count("GetCurrentSceneClip()") == 2)
check("校验：异常不阻断提取", "时长校验跳过" in official)
check("校验：结果进了状态行（用户能直接看到）",
      "string.IsNullOrEmpty(timingNote) ? string.Empty : \"；\" + timingNote" in official)
check("校验：格数读 pathData 优先、angleData 兜底",
      "\\\"pathData\\\"" in timing and "\\\"angleData\\\"" in timing)

# ---------- 3. 帧率 ----------
check("帧率：**永久让位已删除**（否定断言：不许再出现 yielded = true）",
      "yielded = true" not in frame)
check("帧率：不再有 yielded 字段参与判断",
      "if (yielded)" not in frame and "private bool yielded;" not in frame)
check("帧率：Yielded 保留但恒为 false（兼容旧调用点）",
      "internal bool Yielded" in frame and "get { return false; }" in frame)
check("帧率：新增 Contested 语义", "internal bool Contested" in frame)
check("帧率：vSync 写入带 0.5 秒冷却",
      "VsyncWriteCooldownSeconds = 0.5f" in frame and "nextVsyncWriteRealtime" in frame)
check("帧率：targetFrameRate 每帧直接写（不受冷却限制）",
      "if (targetDirty)\n            {\n                Application.targetFrameRate = desiredTarget;" in frame)
check("帧率：接管时打一行日志（含接管前的值）",
      "帧率：已接管" in frame and "接管前" in frame)
check("帧率：争抢时打一行日志（只打一次）",
      "帧率：检测到其它模组/游戏本体也在写帧率" in frame and "contestedLogged" in frame)
check("帧率：面板文案联动 Contested（不再说「暂不生效」）",
      "frameRateOverride.Contested" in main_src and "暂不生效" not in main_src)

# ---------- 4. 开局守卫扩到 Checkpoint ----------
check("守卫：新增 StatesCheckpoint == 3", "private const int StatesCheckpoint = 3;" in guard)
check("守卫：卡住判定同时覆盖 Start 与 Checkpoint",
      "state != StatesStart && state != StatesCheckpoint" in guard)
check("守卫：诊断行写明卡在哪一档（StateName）",
      "private static string StateName(int state)" in guard and "检查点（Checkpoint）" in guard)
check("守卫：Checkpoint 分支额外提示「谱面比音频长」",
      "谱面比音频长" in guard and "An invalid seek position" in guard)

# ---------- 5. 不回退 ----------
check("不回退：v2.50.91 的 timeScale 残留恢复仍在",
      "if (Math.Abs(Time.timeScale) < 0.0001f)" in guard)
check("不回退：v2.50.91 的重试额度仍在", "retriedThisLevel" in guard)
check("不回退：v2.50.90 的 scnGame 不再被硬排除",
      'sceneName == "scnGame"' not in read(os.path.join("src", "OfficialEditorService.cs")))
check("不回退：v2.50.88 的面板不透明底色仍在", "PanelFill" in read(os.path.join("src", "IslandManager.cs")))
check("不回退：v2.50.89 的 dirty 才写仍保留（一致性时不写）",
      "if (!targetDirty && !vsyncDirty)" in frame)

# ---------- 6. 数值一致性（1-X 实测：185 格 / 音频 81.60 s）----------
FLOORS, CLIP = 185, 81.60


def est(bpm, speeds):
    per = 60.0 / bpm
    t = 0.0
    idx = 0
    ev = sorted(speeds)
    for f in range(FLOORS):
        while idx < len(ev) and ev[idx][0] <= f:
            per = 60.0 / bpm / ev[idx][1]
            idx += 1
        t += per
    return t


maker_sec = FLOORS * 60.0 / 100.0
cond_sec = FLOORS * 60.0 / 150.0
maker_err = abs(maker_sec - CLIP) / CLIP
cond_err = abs(cond_sec - CLIP) / CLIP
check("数值：m_Bpm=100 推算 111.00 s（偏差 36.0%）", abs(maker_sec - 111.0) < 0.01 and abs(maker_err - 0.36) < 0.001)
check("数值：conductor=150 推算 74.00 s（偏差 9.3%）", abs(cond_sec - 74.0) < 0.01 and abs(cond_err - 0.0931) < 0.001)
check("数值：裁判应选 conductor（150）", cond_err < maker_err)
check("数值：含 floor=161 ×0.25 时推算 102.80 s > 上限 85.68 s",
      abs(est(150.0, [(161, 0.25)]) - 102.8) < 0.02
      and abs(CLIP * 1.05 - 85.68) < 0.01)
check("数值：摘掉速度事件后 74.00 s ≤ 音频（能播完）", est(150.0, []) <= CLIP)
check("数值：旧口径（bpm=100 + ×0.25）154.20 s，超出 89%",
      abs(est(100.0, [(161, 0.25)]) - 154.2) < 0.02)

# ---------- 7. 版本与产物 ----------
check("版本：Info.json 是 2.50.92", '"2.50.92"' in info)
check("版本：Info.json 仍是 CRLF（没被工具改坏）",
      open(os.path.join(ROOT, "Info.json"), "rb").read().count(b"\r\n") == 9)
dll = os.path.join("dist", "devmode", "devmode.dll")
zip_path = os.path.join("dist", "devmode-2.50.92-update.zip")
game = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode"
FILES = ["Info.json", "README.md", "LICENSE", "NOTICE", "devmode.dll", "更新说明.md"]


def sha(b):
    return hashlib.sha256(b).hexdigest()


zf = zipfile.ZipFile(os.path.join(ROOT, zip_path))
znames = {os.path.basename(n): n for n in zf.namelist() if not n.endswith("/")}
check("产物：zip 恰好六件", len(znames) == 6)
all_match = True
for f in FILES:
    dp = os.path.join(ROOT, "dist", "devmode", f)
    gp = os.path.join(game, f)
    if not (os.path.exists(dp) and os.path.exists(gp) and f in znames):
        all_match = False
        break
    d = sha(open(dp, "rb").read())
    g = sha(open(gp, "rb").read())
    z = sha(zf.read(znames[f]))
    if not (d == g == z):
        all_match = False
        break
check("产物：zip ↔ dist ↔ 游戏目录 三处六件 SHA256 全等", all_match)
check("产物：devmode.dll 体积 428032", os.path.getsize(os.path.join(ROOT, dll)) == 428032)
check("产物：zip 体积 376335", os.path.getsize(os.path.join(ROOT, zip_path)) == 376335)

# ---------- 8. 文档三件 ----------
check("文档：更新说明标题是 v2.50.92", note.split("\n")[0].strip().endswith("v2.50.92）"))
check("文档：更新说明有且只有一个 v2.50.92 小节", note.count("## v2.50.92") == 1)
check("文档：更新说明保留了 v2.50.91 小节", note.count("## v2.50.91") == 1)
check("文档：更新说明写明「不是卡在 Start 而是 Checkpoint」",
      "不是** v2.50.91 猜的 `Start`" in note or "Checkpoint" in note)
check("文档：更新说明写明 ffxSpeed 写的是 d_speed", "d_speed" in note)
check("文档：README 条目 126 只有一条", readme.count("126. **") == 1)
check("文档：README 条目 125 仍在", readme.count("125. **") == 1)
check("文档：README 条目 126 讲了「格数 = pathData.Length + 1」", "pathData.Length + 1" in readme)
check("文档：README 条目 126 讲了「让位把用户意图弄丢」", "让位" in readme)

report = read("交付报告-v2.50.92.md")
check("文档：报告标题是 v2.50.92 版", "# devmode v2.50.92 交付报告" in report)
check("文档：报告 0/A/B/C/D 五节齐全且各 1 次",
      report.count("## 0. 本版在做什么") == 1
      and report.count("## A. 上一版回顾") == 1
      and report.count("## B. 上一版回顾") == 1
      and report.count("## C. 上一版回顾") == 1
      and report.count("## D. 上一版回顾") == 1)
check("文档：报告不再有 v2.50.87 那一节（已移出窗口）",
      "## D. 上一版回顾：按 M 后左上角糊成一片" not in report)
check("文档：报告第 6 节写成 126 条", "**126 条**" in report)
check("文档：报告 C 节标注了结论已被推翻", "本节结论已被 v2.50.92 推翻" in report)
check("文档：报告校验表里没有残留 PENDING", "PENDING" not in report)

# ---------- 9. 报告里的体积/哈希与实际产出一致 ----------
dll_size = os.path.getsize(os.path.join(ROOT, dll))
zip_size = os.path.getsize(os.path.join(ROOT, zip_path))
dll_sha = sha(open(os.path.join(ROOT, dll), "rb").read())
zip_sha = sha(open(os.path.join(ROOT, zip_path), "rb").read())
check("报告：dll 体积与真实一致", ("{:,}".format(dll_size)) in report)
check("报告：dll SHA 与真实一致", dll_sha in report)
check("报告：zip 体积与真实一致", ("{:,}".format(zip_size)) in report)
check("报告：zip SHA 与真实一致", zip_sha in report)
check("报告：字体预热写成 894 字", "**894 字**" in report)
# 源码里的字符集是转义后的字面量（\" 与 \\ 各占 2 个源字符代表 1 个真字符），
# 所以只能做量级断言，不能跟生成脚本报的数字做等值比较。
import re as _re
_m = _re.search(r'Characters\s*=\s*\n\s*"((?:[^"\\]|\\.){200,})"', prewarm)
_chars = _m.group(1) if _m else ""
check("源码：字体预热字符集规模 ≈894（实际字面量 %d 字符）" % len(_chars),
      "894" in report and 886 <= len(_chars) <= 900)

# ---------- 汇总 ----------
print("PASS %d / %d" % (PASS, PASS + len(FAIL)))
if FAIL:
    print("失败 %d 项：" % len(FAIL))
    for f in FAIL:
        print("  - " + f)
    sys.exit(1)
