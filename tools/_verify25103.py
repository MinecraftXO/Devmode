#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v2.50.103 校验：提取体检 + 三个实用工具 + 更新说明入库。

跑法：python tools/_verify25103.py
"""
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


audit = src('ExtractionAudit.cs')
tools = src('ExtractionTools.cs')
service = src('OfficialEditorService.cs')
main = src('Main.cs')
assets = src('LevelAssets.cs')
csproj = read(os.path.join(ROOT, 'ADOFAIMemorySwitches.csproj'))
readme = read(os.path.join(ROOT, 'README.md'))
notes = read(os.path.join(ROOT, 'docs', '更新说明.md'))
prewarm = src('UmmFontPrewarmChars.cs')
info = read_bytes(os.path.join(ROOT, 'Info.json'))

print('== 1. 提取体检：纯只读对拍 ==')
check('新增 ExtractionAudit.cs', os.path.isfile(os.path.join(SRC, 'ExtractionAudit.cs')))
check('新增 ExtractionTools.cs', os.path.isfile(os.path.join(SRC, 'ExtractionTools.cs')))
check('行数固定 6', 'internal const int LineCount = 6;' in audit)
check('有 IdleLines 占位', 'internal static string[] IdleLines()' in audit)
check('SplitArray 顶层切分', 'internal static List<string> SplitArray(string json, string propertyName)' in audit)
check('StringField 轻量字段读取', 'internal static string StringField' in audit)
check('IntField 轻量字段读取', 'internal static int IntField' in audit)
check('HasField 轻量字段读取', 'internal static bool HasField' in audit)
check('事件按 eventType 计数', 'CountEventTypes' in audit)
check('装饰按图片名计数', 'CountDecorationImages' in audit)
check('重复变速格判据', 'CollectSpeedFloors' in audit)
check('判据认 beatsPerMinute / speedType', 'HasField(action, "beatsPerMinute") || HasField(action, "speedType")' in audit)
check('编辑器 UI 图片黑名单三关键词', all(
    h in audit for h in ['selection_borders', 'player-bubble', 'addparticle']))
check('IsEditorOnlyImage 大小写不敏感', 'StringComparison.OrdinalIgnoreCase' in audit)
check('异常只认「谱面自带数据还被补一层」', 'bool nativeData = report.BaseActions > 0 || report.BaseDecorations > 0;' in audit)
check('烘焙型不算异常', '烘焙型官谱 baseline 本来就是空壳' in audit or '场景烘焙型，事件全部来自组件还原' in audit)
check('完整报告含 ffx 类型段落', '场景 ffx 组件类型' in audit)
check('报告落盘失败不影响提取', '报告写不出去不该让提取失败' in audit)
check('推荐目录回填第 6 行', 'internal static void SetRecommendedFolder' in audit)
check('Lines[5] 判空（防御）', 'Last.Lines[5] != null' in audit)

print()
print('== 2. 提取流程接线顺序 ==')
check('补全前内存快照', 'string baselineJson = json;' in service)
check('快照说明「不依赖磁盘原文件」', '磁盘上根本找不到可比的那一份' in service)
check('快照在所有补全之前', service.index('string baselineJson = json;') < service.index('bool hasNativeSpeed'))
check('ffx 类型扫描只在烘焙型', 'sceneBaked ? ExtractionTools.ScanFfxTypeNames()' in service)
check('写盘后读回真正落盘的文件', 'string finalJson = File.ReadAllText(export.AdofaiPath);' in service)
check('Compare 在 ExportWorld 之后', service.index('ExtractionAudit.Compare(') > service.index('LevelAssets.ExportWorld('))
check('体检传缺图数', 'export.MissingImages' in service)
check('体检异常不拖垮提取', '提取体检跳过（不影响提取）' in service)
check('结论进 Status', '+ auditNote' in service)
check('日志有体检行', 'logger.Log("提取体检：" + audit.Lines[0])' in service)
check('WorldExport 透出 MissingImages', 'internal int MissingImages;' in assets)
check('ExportWorld 填 MissingImages', 'export.MissingImages = report.MissingImages;' in assets)

print()
print('== 3. 三个实用工具 ==')
check('素材发现后台线程', 'ThreadPool.QueueUserWorkItem' in tools and 'AssetScanRunning' in tools)
check('素材发现只推荐不写设置', '只推荐' in tools or '点「填入素材目录」才生效' in tools)
check('素材发现候选根含下载夹', 'SpecialFolder.UserProfile), "Downloads"' in tools)
check('素材发现有限流', 'MaxFilesPerRoot' in tools and 'MaxMissingNamesToSearch' in tools)
check('修复要求本模组清单', 'devmode_export.txt' in tools)
check('修复拒绝工坊谱', '/steamapps/workshop/content/' in tools)
check('修复改前备份', 'bak_体检修复_' in tools)
check('修复只删重复 SetSpeed', 'nativeSpeedFloors' in tools)
check('修复保留匿名 texture.png', '匿名 texture.png 一律留着' in tools)
check('修复报前后计数', 'result.BeforeActions' in tools and 'result.AfterDecos' in tools)
check('ReplaceArray 缺键宽容', 'if (key < 0) return json;' in tools)
check('诊断包五个文本条目', all(
    e in tools for e in ['提取体检.txt', '设置.txt', '环境.txt', '模组日志.txt', '日志尾部.txt']))
check('诊断包含 dll SHA256', 'SHA256.Create()' in tools)
check('诊断包含日志尾部 2000 行', 'TailLog(persistentRoot, 2000)' in tools)
check('诊断包保留别的模组探针', '含其它模组探针与异常堆栈' in tools)
check('ffx 类型扫描', 'internal static string[] ScanFfxTypeNames()' in tools)

print()
print('== 4. 面板：控件数恒定（v2.50.100 崩溃链） ==')
check('新卡片存在', 'basic.audit' in main and '官谱提取体检 / 实用工具' in main)
check('体检 6 行永远画', 'for (int auditLine = 0; auditLine < structAuditLines.Length; auditLine++)' in main)
check('struct 快照字段齐', all(
    f in main for f in ['structAuditLines', 'structAuditAvailable', 'structRecommendedFolder',
                        'structAssetScanRunning', 'structToolStatus']))
check('快照在 Layout 趟刷新', 'structAuditLines[i] = (i < lines.Length ? lines[i] : "") ?? "";' in main)
check('可用性用 GUI.enabled 置灰', 'GUI.enabled = auditGuiEnabled' in main)
check('5 个按钮永远画', all(
    b in main for b in ['复制体检报告', '导出诊断包', '扫描素材目录', '填入素材目录', '修复旧副本（先备份）']))
check('后台线程结果主线程回填', 'ExtractionAudit.SetRecommendedFolder(recommended)' in main)
check('RecentDevLog 加锁', 'lock (devLog)' in main)
check('诊断包入口', 'private static string QueueDiagnosticZip()' in main)
check('素材扫描入口', 'private static void QueueAssetFolderScan()' in main)
check('没加常驻浮层（否定）', 'GUILayout.' not in tools and 'GUI.Label' not in tools)

print()
print('== 5. 工程债：更新说明入库 ==')
check('docs/更新说明.md 存在', os.path.isfile(os.path.join(ROOT, 'docs', '更新说明.md')))
check('csproj 构建时拷贝文档', 'docs\\更新说明.md' in csproj)
check('拷贝带 Exists 条件', "Condition=\"Exists('$(MSBuildProjectDirectory)\\docs\\更新说明.md')\"" in csproj)
check('dist 那份与 docs 字节一致',
      read_bytes(os.path.join(DIST, 'devmode', '更新说明.md')) == read_bytes(os.path.join(ROOT, 'docs', '更新说明.md')))
check('docs 不在 .gitignore', '\ndocs/' not in read(os.path.join(ROOT, '.gitignore')))
check('.gitignore 注释已更新', 'v2.50.103' in read(os.path.join(ROOT, '.gitignore')))
check('打包目录没有 .bak 混入', not any(
    '.bak' in n for n in os.listdir(os.path.join(DIST, 'devmode'))))

print()
print('== 6. 版本与文档 ==')
check('Info.json 版本 2.50.103', b'"Version": "2.50.103"' in info)
check('更新说明头行 2.50.103', notes.splitlines()[0].startswith('# devmode 更新说明（最新 v2.50.103）'))
check('更新说明有 103 小节', '## v2.50.103 新增：提取体检' in notes)
check('更新说明提到自动对拍判据', '补全前' in notes and '逐图片名' in notes)
check('更新说明提到三个工具', all(k in notes for k in ['素材目录自动发现', '存量副本一键修复', '一键诊断包']))
check('更新说明提到工坊谱不改写', '工坊谱绝不就地改写' in notes)
check('README 条目到 135', '135. **' in readme)
check('README 135 记「缺的是自动对拍」', '缺的不是玩法，是自动对拍' in readme)
check('README 135 记内存快照', 'baseline 必须是内存快照' in readme)
check('README 135 记控件恒定', '新卡片控件数恒定' in readme)
check('字体预热含新文案', all(c in prewarm for c in ['体', '检', '诊', '素', '材', '备']))

print()
print('== 7. 产物 ==')
dll = os.path.join(DIST, 'devmode', 'devmode.dll')
zip_path = os.path.join(DIST, 'devmode-2.50.103-update.zip')
six = ['devmode.dll', 'Info.json', 'README.md', '更新说明.md', 'LICENSE', 'NOTICE']
check('dll 体积 477,184', os.path.getsize(dll) == 477184, str(os.path.getsize(dll)))
check('dll SHA256', sha(dll) == 'ae8592ede1472cbff327df2d669cf920dc78f4e7848ea0d8df7824ffeb6dbc52', sha(dll))
check('zip 体积 419,037', os.path.getsize(zip_path) == 419037, str(os.path.getsize(zip_path)))
check('zip SHA256', sha(zip_path) == 'afadec2cd572a2d967e921fda956c8cd325a1f989d01fd79b281f4ced770b977', sha(zip_path))
with zipfile.ZipFile(zip_path) as handle:
    names = handle.namelist()
    zhashes = {n: hashlib.sha256(handle.read(n)).hexdigest() for n in names}
check('zip 正好六件', len(names) == 6 and set(names) == set(six), str(names))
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
