#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v2.50.104 校验：官谱运镜原文还原（Encode 展平 → 按原文恢复）。

跑法：python tools/_verify25104.py
"""
import ast
import hashlib
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'src')
DIST = os.path.join(ROOT, 'dist')
GAME = r'D:/steam/steamapps/common/A Dance of Fire and Ice/Mods/devmode'

PASS = 0
FAIL = []


def check(name, cond, detail=''):
    global PASS
    if cond:
        PASS += 1
        print('  PASS  ' + name)
    else:
        FAIL.append(name + (('  <' + detail + '>') if detail else ''))
        print('  FAIL  ' + name + (('  <' + detail + '>') if detail else ''))


def read(path):
    with open(path, 'r', encoding='utf-8', errors='replace') as handle:
        return handle.read()


def read_bytes(path):
    with open(path, 'rb') as handle:
        return handle.read()


def sha(path):
    return hashlib.sha256(read_bytes(path)).hexdigest()


def src(name):
    return read(os.path.join(SRC, name))


restorer = src('OfficialCameraRestorer.cs')
gb = src('GameBindings.cs')
audit = src('ExtractionAudit.cs')
tools = src('ExtractionTools.cs')
service = src('OfficialEditorService.cs')
main = src('Main.cs')
prewarm = src('UmmFontPrewarmChars.cs')
readme = read(os.path.join(ROOT, 'README.md'))
notes = read(os.path.join(ROOT, 'docs', '更新说明.md'))
info = read(os.path.join(ROOT, 'Info.json'))

print('=== A. 新模块与官谱原文定位 ===')
check('src/OfficialCameraRestorer.cs 存在', os.path.isfile(os.path.join(SRC, 'OfficialCameraRestorer.cs')))
check('类声明', 'internal static class OfficialCameraRestorer' in restorer)
check('FindOriginal 存在', 'internal static string FindOriginal(' in restorer)
check('Restore 主入口', 'internal static Result Restore(' in restorer)
check('根因注释写明 Encode 展平', 'levelData.Encode()' in restorer and '运行时展平' in restorer)
check('SongKey 从 settings 窗口取', 'json.IndexOf("\\"settings\\""' in restorer)
check('富文本标签剥离', 'RichTextTag' in restorer and '<[^>]*>' in restorer)
check('歌名去空白 + 小写', 'Whitespace.Replace' in restorer and 'ToLowerInvariant()' in restorer)
check('根目录裸文件判据：无扩展名', "name.IndexOf('.') >= 0" in restorer)
check('根目录裸文件判据：含 angleData', 'text.Contains("\\"angleData\\"")' in restorer)
check('内置 TextAsset 兜底', 'TryLoadInternalLevelJson' in restorer)
check('歌名严格相等才认', 'SongKey(text), key, StringComparison.Ordinal' in restorer)

print('=== B. 倍率只从时间字段取（本版最大的坑）===')
check('RateFromSortedAngleOffsets 存在', 'private static double RateFromSortedAngleOffsets(' in restorer)
check('RateFromFloorDurations 存在', 'private static double RateFromFloorDurations(' in restorer)
check('ComputeRate 先调 angleOffset 判据',
      restorer.find('double rate = RateFromSortedAngleOffsets(') < restorer.find('rate = RateFromFloorDurations('))
check('注释写明「对 360 取模」不能拿 angleData 算倍率', '对 360 取模' in restorer and '不能**拿来算倍率' in restorer)
check('否定：旧的 angleData 逐格比值已删除', 'ratios.Add(b / a)' not in restorer)
check('格数不同即放弃', 'originalAngles.Count != liveAngles.Count) return 0.0' in restorer)
check('NonZeroOffsets 过滤零值', 'private static List<double> NonZeroOffsets(' in restorer and 'Math.Abs(offset) > 1e-6' in restorer)
check('angleOffset 比值必须全部一致', 'Math.Abs(ratio - median) > Math.Max(0.002' in restorer)
check('duration 判据允许少量丢事件的 floor', 'outliers <= Math.Max(2, ratios.Count / 10)' in restorer)
check('无可比时间字段时兜底 1.0', 'return 1.0;' in restorer)
check('ScaleTiming 存在', 'private static string ScaleTiming(' in restorer)
check('时间字段正则只含 duration / angleOffset', '(?:duration|angleOffset)' in restorer
      and 'private static readonly Regex TimingField' in restorer)
check('rate≈1 时原样返回', 'Math.Abs(rate - 1.0) < 1e-6) return element' in restorer)

print('=== C. 还原主流程（只换运镜、幂等、fail open）===')
check('Result 结构齐备', all(k in restorer for k in ('internal bool Applied;', 'internal string Json;',
      'internal string Short = "";', 'internal string Source = "";', 'internal double Rate = 1.0;')))
check('LastNote / LastShort / Remember', all(k in restorer for k in ('LastNote { get; private set; }',
      'LastShort { get; private set; }', 'private static void Remember(')))
check('只保留 live 的非运镜事件', 'else kept.Add(action);' in restorer
      and '== CameraEvent) liveCameras.Add(action)' in restorer)
check('原文只取 MoveCamera', '== CameraEvent) originalCameras.Add(action)' in restorer)
check('幂等：条数相同', 'liveCameras.Count == originalCameras.Count' in restorer)
check('幂等：相对球条数相同', 'CountPlayer(liveCameras) == CountPlayer(originalCameras)' in restorer)
check('按 (floor, angleOffset) 排序', 'merged.Sort(' in restorer and 'a.Floor.CompareTo(b.Floor)' in restorer)
check('排序带 Order 稳定判据', 'a.Order.CompareTo(b.Order)' in restorer)
check('用 ReplaceArray 写回 actions', 'ExtractionTools.ReplaceArray(liveJson, "actions", finalActions)' in restorer)
check('倍率不明时放弃', 'if (rate <= 0.0)' in restorer)
check('找不到原文时 fail open', '保持 levelData.Encode 的结果' in restorer)
check('异常时原样放行', 'result.Json = liveJson;' in restorer and '原样放行' in restorer)
check('Note 写明还原前后条数', '运镜还原：MoveCamera " + liveCameras.Count' in restorer)
check('Short 写明相对球条数', '运镜已还原 " + originalCameras.Count' in restorer)
check('缩放用 InvariantCulture', 'CultureInfo.InvariantCulture' in restorer)

print('=== D. 接入点 ===')
check('GameBindings 调用还原', 'OfficialCameraRestorer.Restore(' in gb)
check('还原在 ApplySongFilename 之后',
      0 < gb.find('ApplySongFilename(full, songFilename)') < gb.find('OfficialCameraRestorer.Restore('))
check('还原在 return full 之前',
      0 < gb.find('OfficialCameraRestorer.Restore(') < gb.find('return full;'))
check('传游戏根目录', 'AppDomain.CurrentDomain.BaseDirectory' in gb)
check('还原异常不影响提取', '运镜还原跳过（不影响提取）' in gb)
check('Compare 扩为 10 参', 'string cameraNote, string cameraShort)' in audit)
check('Report.CameraNote 字段', 'internal string CameraNote = "";' in audit)
check('报告全文新增 [运镜还原]', 'text.AppendLine("[运镜还原] "' in audit)
check('面板结论行加运镜短语', 'if (!string.IsNullOrEmpty(cameraShort)) verdict += "；" + cameraShort;' in audit)
check('面板仍固定 6 行（否定：没有加行）', 'internal const int LineCount = 6;' in audit)
check('OfficialEditorService 传 LastNote', 'OfficialCameraRestorer.LastNote' in service)
check('OfficialEditorService 传 LastShort', 'OfficialCameraRestorer.LastShort' in service)
check('ReplaceArray 提为 internal', 'internal static string ReplaceArray(' in tools)
check('RepairOfficialCopy 调运镜还原', 'OfficialCameraRestorer.Result camera = OfficialCameraRestorer.Restore(' in tools)
check('顺序：两次 ReplaceArray 在 Restore 之前',
      0 < tools.find('updated = ReplaceArray(updated, "decorations", keptDecos);')
        < tools.find('OfficialCameraRestorer.Result camera'))
check('早退判据纳入 cameraApplied', 'result.RemovedDecos == 0 && !cameraApplied' in tools)
check('RepairResult.CameraNote', 'internal string CameraNote = "";' in tools)
check('修复状态行带运镜结论', 'result.CameraNote.Length > 0 ? "；" + result.CameraNote' in tools)
check('三道门槛：清单', 'devmode_export.txt' in tools)
check('三道门槛：工坊谱拒绝', '/steamapps/workshop/content/' in tools)
check('三道门槛：改前备份', '.bak_体检修复_' in tools)
check('按钮数不变（修复按钮仍在）', '修复旧副本（先备份）' in main)
check('面板 6 行快照仍在', 'structAuditLines.Length' in main)

print('=== E. 文档与版本 ===')
check('Info.json 版本 2.50.104', '"Version": "2.50.104"' in info)
check('README 第 136 条', '136. **' in readme and 'v2.50.104' in readme)
check('README 写明倍率不能从 angleData 取', '倍率不能从 `angleData` 取' in readme)
check('更新说明头 v2.50.104', notes.splitlines()[0].startswith('# devmode 更新说明（最新 v2.50.104）'))
check('更新说明新增 v2.50.104 小节', '## v2.50.104 修复：官谱提取把「相对球」运镜展平了' in notes)
check('更新说明写明 397→365 / 111→74', '**397 条**' in notes and '**111**' in notes and '**365 条**' in notes)
check('.gitignore 忽略抽帧目录', '_vid_frames/' in read(os.path.join(ROOT, '.gitignore')))
prewarm_line = next((l for l in prewarm.splitlines() if l.strip().startswith('"') and len(l) > 200), '')
prewarm_chars = ast.literal_eval(prewarm_line.strip().rstrip(';')) if prewarm_line else ''
check('字体预热 931 字', len(prewarm_chars) == 931, str(len(prewarm_chars)))
check('docs 与 dist 更新说明字节一致',
      read_bytes(os.path.join(ROOT, 'docs', '更新说明.md')) == read_bytes(os.path.join(DIST, 'devmode', '更新说明.md')))

print('=== F. 构建产物 ===')
dll = os.path.join(DIST, 'devmode', 'devmode.dll')
zip_path = os.path.join(DIST, 'devmode-2.50.104-update.zip')
six = ['devmode.dll', 'Info.json', 'README.md', '更新说明.md', 'LICENSE', 'NOTICE']
check('dll 体积 485,376', os.path.getsize(dll) == 485376, str(os.path.getsize(dll)))
check('dll SHA256', sha(dll) == '0ea43895d34f3cb0cdea6c9cca2c6d90cb5692e61539ed78f01a7848434cd1a8', sha(dll))
check('zip 体积 425,103', os.path.getsize(zip_path) == 425103, str(os.path.getsize(zip_path)))
check('zip SHA256', sha(zip_path) == 'e36dc7de65a550c0a1a0ad559e1f61c368d6250f4f4528084a0aa6e7cac10ae7', sha(zip_path))
with zipfile.ZipFile(zip_path) as handle:
    names = handle.namelist()
    zhashes = {n: hashlib.sha256(handle.read(n)).hexdigest() for n in names}
check('zip 正好六件', len(names) == 6 and set(names) == set(six), str(names))
check('打包目录没有 .bak（否定）', not any(n.endswith('.bak') or '.bak_' in n for n in names))
for name in six:
    local = os.path.join(DIST, 'devmode', name)
    deployed = os.path.join(GAME, name)
    check('zip 内一致 ' + name, zhashes.get(name) == sha(local))
    check('部署一致 ' + name, os.path.isfile(deployed) and read_bytes(deployed) == read_bytes(local))

print()
print('=' * 56)
print('通过 %d 项，失败 %d 项' % (PASS, len(FAIL)))
if FAIL:
    for item in FAIL:
        print('  ! ' + item)
    sys.exit(1)
print('全部通过')
