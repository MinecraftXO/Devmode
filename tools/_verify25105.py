#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v2.50.105 校验：移动视角「所有配置都要读取」+ 全字段幂等判据。

跑法：python tools/_verify25105.py
D 段会用游戏目录里的真实官谱 / 提取副本复刻新判据，不依赖任何 mock 数据。
"""
import ast
import copy
import hashlib
import json
import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'src')
DIST = os.path.join(ROOT, 'dist')
GAME = r'D:/steam/steamapps/common/A Dance of Fire and Ice/Mods/devmode'
GAME_ROOT = r'D:/steam/steamapps/common/A Dance of Fire and Ice'
WORLDS = r'C:/Users/miden/Documents/A Dance of Fire and Ice/Worlds'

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

FIELDS = ['floor', 'eventType', 'duration', 'angleOffset', 'ease', 'dontDisable',
          'minVfxOnly', 'eventTag', 'zoom', 'position', 'relativeTo', 'rotation', 'active']

print('=== A. 13 项配置全集与读取器 ===')
block = restorer[restorer.find('internal static readonly string[] CameraFields'):]
block = block[:block.find('};') + 2]
check('CameraFields 常量存在', 'internal static readonly string[] CameraFields' in restorer)
for field in FIELDS:
    check('字段已列出 ' + field, '"' + field + '"' in block)
check('正好 13 项（没有多列）', block.count('"') == 26, str(block.count('"')))
check('字段名正则 FieldKey', 'private static readonly Regex FieldKey' in restorer
      and '[A-Za-z_][A-Za-z0-9_]*' in restorer)
check('ReadFieldNames 存在', 'private static List<string> ReadFieldNames(' in restorer)
check('未知新字段自动追加（不是白名单）',
      'Array.IndexOf(CameraFields, name) < 0' in restorer and '不是白名单' in restorer)
check('RawField 支持字符串值', "element[k] == '\"'" in restorer)
check('RawField 支持数组值', "element[k] == '['" in restorer)
check('RawField 支持标量值', "element[end] != ',' && element[end] != '}'" in restorer)
check('NormalizeField 存在', 'private static string NormalizeField(' in restorer)
check('时间字段按 scale 归一', 'if (timing) value *= scale;' in restorer)
check('数值统一 6 位小数', '"0.######"' in restorer)
check('CountField 存在', 'private static int CountField(' in restorer)
check('FieldWiseEqual 存在', 'private static bool FieldWiseEqual(' in restorer)
check('FieldWiseEqual 逐字段列出差异', 'diffs.Add(field + " 差 " + bad + " 条")' in restorer)
check('条数不同也算差异而不是静默 false', 'diffs.Add("条数 " + originalCameras.Count' in restorer)
check('FillFields 产出 4 份数据', all(k in restorer for k in (
    'result.Fields = fields.ToArray()', 'result.FieldHits = hits.ToArray()',
    'result.FieldDiffs = diffs.ToArray()', 'result.FieldNote = "移动视角配置：')))
check('命中数格式 原文 / Encode', '" 原文 " + CountField(originalCameras, field)' in restorer
      and '" / Encode " + CountField(liveCameras, field)' in restorer)

print('=== B. 全字段幂等判据与外层包装 ===')
check('Restore 仍是主入口', 'internal static Result Restore(' in restorer)
check('拆出 RestoreCore', 'private static Result RestoreCore(' in restorer)
check('Restore 外层调 FillFields', 'FillFields(result, result.OriginalCameraItems, liveCameras);' in restorer)
check('Restore 外层调 PublishFields', 'PublishFields(result);' in restorer)
check('外层统计失败也不影响提取', '统计失败（不影响提取）' in restorer)
check('Result 新增 4 个字段报告', all(k in restorer for k in (
    'internal string[] Fields = new string[0];', 'internal string[] FieldHits = new string[0];',
    'internal string[] FieldDiffs = new string[0];', 'internal string FieldNote = "";')))
check('Result 保存两组事件', all(k in restorer for k in (
    'internal List<string> OriginalCameraItems', 'internal List<string> LiveCameraItems')))
check('4 个静态快照属性', all(k in restorer for k in (
    'LastFields { get; private set; }', 'LastFieldHits { get; private set; }',
    'LastDiffs { get; private set; }', 'LastFieldNote { get; private set; }')))
check('PublishFields 发布全部快照', 'LastFieldNote = result.FieldNote ?? "";' in restorer)
check('幂等判据保留条数', 'liveCameras.Count == originalCameras.Count' in restorer)
check('幂等判据保留 Player 数', 'CountPlayer(liveCameras) == CountPlayer(originalCameras)' in restorer)
check('幂等判据新增全字段比对', '&& fieldEqual)' in restorer)
check('判据顺序：条数 → Player → 全字段',
      restorer.find('liveCameras.Count == originalCameras.Count')
      < restorer.find('CountPlayer(liveCameras) == CountPlayer(originalCameras)')
      < restorer.find('&& fieldEqual)'))
check('FieldWiseEqual 在幂等判断前算好',
      0 < restorer.find('bool fieldEqual = FieldWiseEqual(') < restorer.find('&& fieldEqual)'))
check('时间字段按倍率归一后比（幂等不被精度差破坏）',
      'NormalizeField(field, RawField(originalCameras[i], field), rate)' in restorer)
check('Short 带读到的字段数', '· 读到 " + cameraFields.Count + " 项配置' in restorer)
check('原有 fail open 全在', all(k in restorer for k in (
    'if (rate <= 0.0)', '保持 levelData.Encode 的结果', 'result.Json = liveJson;')))
check('原有还原主流程未动', all(k in restorer for k in (
    'ExtractionTools.ReplaceArray(liveJson, "actions", finalActions)',
    'a.Floor.CompareTo(b.Floor)', 'a.Order.CompareTo(b.Order)')))

print('=== C. 体检报告与日志接入（面板行数不变）===')
check('报告全文新增 [运镜字段]', 'text.AppendLine("[运镜字段] "' in audit)
check('报告逐行列出命中数', 'foreach (string hit in OfficialCameraRestorer.LastFieldHits)' in audit)
check('报告列出逐条差异', 'OfficialCameraRestorer.LastDiffs.Length == 0' in audit)
check('报告说明原文 / Encode 口径', '原文 / Encode 两组逐字段命中数' in audit)
check('[运镜还原] 节仍在', 'text.AppendLine("[运镜还原] "' in audit)
check('Compare 签名仍是 10 参', 'string cameraNote, string cameraShort)' in audit)
check('面板仍固定 6 行', 'internal const int LineCount = 6;' in audit)
check('GameBindings 打字段日志', 'camera.FieldNote' in gb
      and 'UnityEngine.Debug.Log("[devmode] 官谱提取：" + camera.FieldNote)' in gb)
check('字段日志在原还原结论之后',
      0 < gb.find('"[devmode] 官谱提取：" + camera.Note')
        < gb.find('"[devmode] 官谱提取：" + camera.FieldNote'))
check('还原仍在 ApplySongFilename 之后、return full 之前',
      0 < gb.find('ApplySongFilename(full, songFilename)')
        < gb.find('OfficialCameraRestorer.Restore(') < gb.find('return full;'))
check('OfficialEditorService 仍传 LastNote / LastShort',
      'OfficialCameraRestorer.LastNote' in service and 'OfficialCameraRestorer.LastShort' in service)
check('修复旧副本仍调还原', 'OfficialCameraRestorer.Result camera = OfficialCameraRestorer.Restore(' in tools)
check('修复三道门槛不变', all(k in tools for k in (
    'devmode_export.txt', '/steamapps/workshop/content/', '.bak_体检修复_')))
check('面板按钮数不变', '修复旧副本（先备份）' in main and 'structAuditLines.Length' in main)

print('=== D. 真实谱面复刻：旧判据漏判 / 新判据抓到 ===')
KEY = re.compile(r'"([A-Za-z_][A-Za-z0-9_]*)"\s*:')
WS = re.compile(r'\s+')


def compact(action):
    return json.dumps(action, ensure_ascii=False, separators=(',', ':'))


def cameras(path):
    with open(path, 'r', encoding='utf-8') as handle:
        data = json.load(handle)
    return [compact(a) for a in data.get('actions', []) if a.get('eventType') == 'MoveCamera']


def read_fields(groups):
    seen = set()
    for group in groups:
        for element in group:
            seen.update(KEY.findall(element))
    return [k for k in FIELDS if k in seen] + sorted(k for k in seen if k not in FIELDS)


def raw(element, key):
    match = re.search(r'"' + re.escape(key) + r'"\s*:', element)
    if not match:
        return None
    k = match.end()
    while k < len(element) and element[k].isspace():
        k += 1
    if k >= len(element):
        return None
    if element[k] == '"':
        end = k + 1
        while end < len(element):
            if element[end] == '\\':
                end += 2
                continue
            if element[end] == '"':
                end += 1
                break
            end += 1
        return element[k:end]
    if element[k] == '[':
        depth, end = 0, k
        while end < len(element):
            if element[end] == '[':
                depth += 1
            elif element[end] == ']':
                depth -= 1
                if depth == 0:
                    end += 1
                    break
            end += 1
        return WS.sub('', element[k:end])
    end = k
    while end < len(element) and element[end] not in ',}':
        end += 1
    return WS.sub('', element[k:end])


def fmt(value):
    out = '%.6f' % value
    out = out.rstrip('0').rstrip('.')
    return out if out and out != '-0' else '0'


def norm(field, value, scale):
    if value is None:
        return '<缺>'
    timing = field in ('duration', 'angleOffset')
    if not timing and (value.startswith('"') or value.startswith('[')
                       or value in ('true', 'false', 'null')):
        return value
    try:
        number = float(value.rstrip(','))
    except ValueError:
        return value
    if timing:
        number *= scale
    return fmt(number)


def field_equal(a, b, rate, fields):
    diffs = []
    if len(a) != len(b):
        return False, ['条数 %d -> %d' % (len(a), len(b))]
    for field in fields:
        bad = sum(1 for x, y in zip(a, b)
                  if norm(field, raw(x, field), rate) != norm(field, raw(y, field), 1.0))
        if bad:
            diffs.append('%s 差 %d 条' % (field, bad))
    return len(diffs) == 0, diffs


def count(group, key):
    return sum(1 for element in group if raw(element, key) is not None)


def player(group):
    return sum(1 for element in group if raw(element, 'relativeTo') == '"Player"')


def scale_timing(element, rate):
    def repl(match):
        return match.group(1) + fmt(float(match.group(2)) * rate)
    return re.sub(r'("(?:duration|angleOffset)"\s*:)(-?\d+(?:\.\d+)?)', repl, element)


orig_path = os.path.join(GAME_ROOT, 'CI-X')
old_path = os.path.join(WORLDS, 'devmode', 'scnGame', 'main.adofai')
if os.path.isfile(orig_path) and os.path.isfile(old_path):
    orig = cameras(orig_path)
    old = cameras(old_path)
    ideal = [scale_timing(e, 1.5) for e in orig]
    fields = read_fields([orig, old])
    check('真实数据读到 13 项配置', fields == FIELDS, str(fields))
    check('原文 397 条 / Encode 365 条', len(orig) == 397 and len(old) == 365,
          '%d / %d' % (len(orig), len(old)))
    hits = {f: (count(orig, f), count(old, f)) for f in fields}
    check('逐字段命中数与更新说明一致',
          all(hits[f] == expected for f, expected in {
              'floor': (397, 365), 'zoom': (245, 240), 'position': (168, 136),
              'relativeTo': (166, 134), 'rotation': (85, 81), 'active': (7, 7),
          }.items()), str(hits))
    check('Player 条数 111 / 74', player(orig) == 111 and player(old) == 74)

    ok1, _ = field_equal(orig, orig, 1.0, fields)
    check('场景1 原文 vs 原文：新判据判幂等', ok1)
    ok2, diffs2 = field_equal(orig, ideal, 1.5, fields)
    check('场景2 倍率 1.5 的还原结果仍判幂等（归一化有效）', ok2, str(diffs2[:4]))
    ok3, _ = field_equal(orig, old, 1.0, fields)
    check('场景3 Encode 输出被判为需还原', not ok3)

    flat = copy.deepcopy(ideal)
    idx = next(i for i, e in enumerate(flat)
               if raw(e, 'relativeTo') == '"Tile"'
               and raw(e, 'zoom') is not None and raw(e, 'position') is not None)
    action = json.loads(flat[idx])
    action['zoom'] = 100
    action['position'] = [10, 0]
    flat[idx] = compact(action)
    ok4, diffs4 = field_equal(orig, flat, 1.5, fields)
    legacy = (len(orig) == len(flat) and player(orig) == player(flat))
    check('场景4 条数 / Player 都不变，旧判据确实误判「已还原」', legacy)
    check('场景4 新判据抓到差异', not ok4)
    check('场景4 差异字段正是 zoom + position',
          any(d.startswith('zoom 差 1 条') for d in diffs4)
          and any(d.startswith('position 差 1 条') for d in diffs4), str(diffs4[:6]))
else:
    check('真实官谱文件可用（D 段前提）', False, orig_path + ' / ' + old_path)

print('=== E. 文档与版本 ===')
check('Info.json 版本 2.50.105', '"Version": "2.50.105"' in info)
check('README 第 137 条', '137. **' in readme and 'v2.50.105' in readme)
check('README 写明 13 个字段', '13 个字段' in readme)
check('README 写明旧判据的洞', '只看 `条数 + Player 条数`' in readme)
check('更新说明头 v2.50.105', notes.splitlines()[0].startswith('# devmode 更新说明（最新 v2.50.105）'))
check('更新说明新增 v2.50.105 小节', '## v2.50.105 加固：移动视角的「所有配置」都要读取' in notes)
check('更新说明写明 13 项字段表', '| `active` | 7 | 7 |' in notes)
check('更新说明写明四组复刻场景', '条数 / Player 都不变' in notes)
check('.gitignore 忽略抽帧目录', '_vid_frames/' in read(os.path.join(ROOT, '.gitignore')))
prewarm_line = next((l for l in prewarm.splitlines() if l.strip().startswith('"') and len(l) > 200), '')
prewarm_chars = ast.literal_eval(prewarm_line.strip().rstrip(';')) if prewarm_line else ''
check('字体预热仍 931 字', len(prewarm_chars) == 931, str(len(prewarm_chars)))
check('docs 与 dist 更新说明字节一致',
      read_bytes(os.path.join(ROOT, 'docs', '更新说明.md'))
      == read_bytes(os.path.join(DIST, 'devmode', '更新说明.md')))
check('dist Info.json 同步 2.50.105',
      '"Version": "2.50.105"' in read(os.path.join(DIST, 'devmode', 'Info.json')))

print('=== F. 构建产物 ===')
dll = os.path.join(DIST, 'devmode', 'devmode.dll')
zip_path = os.path.join(DIST, 'devmode-2.50.105-update.zip')
six = ['devmode.dll', 'Info.json', 'README.md', '更新说明.md', 'LICENSE', 'NOTICE']
check('dll 存在且非占位', os.path.isfile(dll) and os.path.getsize(dll) > 400000,
      str(os.path.getsize(dll)) if os.path.isfile(dll) else 'missing')
check('zip 名带新版本', os.path.isfile(zip_path), zip_path)
if os.path.isfile(zip_path):
    with zipfile.ZipFile(zip_path) as handle:
        names = handle.namelist()
        zhashes = {n: hashlib.sha256(handle.read(n)).hexdigest() for n in names}
    check('zip 正好六件', len(names) == 6 and set(names) == set(six), str(names))
    check('打包目录没有 .bak（否定）', not any(n.endswith('.bak') or '.bak_' in n for n in names))
    for name in six:
        local = os.path.join(DIST, 'devmode', name)
        deployed = os.path.join(GAME, name)
        check('zip 内一致 ' + name, zhashes.get(name) == sha(local))
        check('部署一致 ' + name,
              os.path.isfile(deployed) and read_bytes(deployed) == read_bytes(local))
    print('  dll SHA256  ' + sha(dll))
    print('  zip SHA256  ' + sha(zip_path))
    print('  dll / zip bytes  %d / %d' % (os.path.getsize(dll), os.path.getsize(zip_path)))

print()
print('=' * 56)
print('通过 %d 项，失败 %d 项' % (PASS, len(FAIL)))
if FAIL:
    for item in FAIL:
        print('  ! ' + item)
    sys.exit(1)
print('全部通过')
