# -*- coding: utf-8 -*-
"""给 verify_deploy.ps1 追加 v2.46 的校验针（用 utf-8-sig 读写，保住 BOM），并清掉旧 zip。"""
import io, os

ROOT = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
PS = os.path.join(ROOT, "tools", "verify_deploy.ps1")

old_tail = "  @{ name = 'v2.45 区间不整理提示';       bytes = $utf16.GetBytes('区间转换为混合球数，未跑轨道整理') }\r\n)"
if not os.path.isfile(PS):
    raise SystemExit("verify_deploy.ps1 not found")
with io.open(PS, "r", encoding="utf-8-sig") as f:
    text = f.read()

if "v2.46 愚人节方块开关" in text:
    print("needles already present, skip")
else:
    if text.count(old_tail) != 1:
        # 兼容 LF 行尾
        alt = old_tail.replace("\r\n", "\n")
        if text.count(alt) == 1:
            old_tail = alt
        else:
            raise SystemExit("anchor not found exactly once (count=%d / %d)" % (text.count(old_tail), text.count(alt)))
    new_tail = old_tail.replace("\r\n)", "") if "\r\n" in old_tail else old_tail[:-1]
    new_tail = new_tail.rstrip("\n")
    nl = "\r\n" if "\r\n" in old_tail else "\n"
    added = nl.join([
        "  ,@{ name = 'v2.46 愚人节方块开关';     bytes = $utf16.GetBytes('愚人节：方块（立方体模式，仅视觉）') }",
        "  ,@{ name = 'v2.46 愚人节漩涡开关';     bytes = $utf16.GetBytes('愚人节：漩涡（轨道螺旋方向反转，仅视觉）') }",
        "  ,@{ name = 'v2.46 整理总开关';         bytes = $utf16.GetBytes('换算后自动整理轨道（去重叠）') }",
        "  ,@{ name = 'v2.46 整理迁移日志';       bytes = $utf16.GetBytes('已把「换算后自动整理轨道」从旧默认值 true 迁移到新默认 false') }",
        "  ,@{ name = 'v2.46 整理迁移标记字段';   bytes = $utf8.GetBytes('TrackUntangleMigrated') }",
        ")",
    ])
    text = text.replace(old_tail, new_tail + nl + added)
    with io.open(PS, "w", encoding="utf-8-sig") as f:
        f.write(text)
    print("patched verify_deploy.ps1")

b = open(PS, "rb").read(3)
print("bom =", list(b))

# 已停用：这里原来是「清掉旧 zip」，用 `"2.4" in f` 匹配，
# 结果把 dist 里 2.40.0~2.45.0 的发布包全删了（只留下 2.18~2.39）。
# 教训：一次性脚本里绝不要用宽匹配删除别的目录的文件；要删就精确点名。
# 发布包保留在 dist 里不碍事，别动它们。
