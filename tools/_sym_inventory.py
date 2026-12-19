# -*- coding: utf-8 -*-
"""把 src 里所有对游戏程序集的反射/补丁引用抽成清单（用于跨版本适配审计）。

归因规则：变量 → 类型名，取「同一文件内、该行之前最近的一次赋值」
（`x = AccessTools.TypeByName("T")` 或 `x = typeof(T)`），避免局部变量名复用（type/t）串味。

输出：
  tools/_sym_inventory.json  —— {"symbols":[...], "types":[...], "instance":[...]}
  stdout                     —— 统计摘要
"""
import json
import os
import re

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_sym_inventory.json")

TYPE_BY_NAME = re.compile(r'AccessTools\.TypeByName\(\s*"([^"]+)"\s*\)')
VAR_ASSIGN = re.compile(r'(\w+)\s*=\s*AccessTools\.TypeByName\(\s*"([^"]+)"\s*\)')
VAR_REQUIRE = re.compile(r'(\w+)\s*=\s*Require(Type|NestedType)\(\s*"([^"]+)"')
# 直接 .NET 反射：  cameraType.GetProperty("instance", ...) / floorType.GetField("x")
DOTNET_MEMBER = re.compile(r'(\w+)\.Get(Field|Property|Method)\(\s*"([^"]+)"')
# 绑定助手（缺失即抛异常，属硬要求）：  RequireField(adoBaseType, "loader")
REQUIRE_MEMBER = re.compile(r'Require(Field|Property|Method)\(\s*(\w+)\s*,\s*"([^"]+)"')
VAR_TYPEOF = re.compile(r'(\w+)\s*=\s*typeof\(\s*([A-Za-z_][\w\.]*)\s*\)')
MEMBER = re.compile(
    r'AccessTools\.(Field|Property|Method|DeclaredMethod|DeclaredField|Constructor)'
    r'\(\s*([A-Za-z_][\w\.]*)\s*(?:,\s*"([^"]*)")?'
)
DECLARED_ALL = re.compile(r'AccessTools\.GetDeclaredMethods\(\s*([A-Za-z_][\w\.]*)\s*\)')
TYPEOF = re.compile(r'typeof\(\s*([A-Za-z_][\w\.]*)\s*\)')
INSTANCE = re.compile(r'\.(GetField|GetProperty|GetMethod|GetMember)\(\s*"([^"]+)"')


def iter_cs():
    for name in sorted(os.listdir(SRC)):
        if name.endswith(".cs"):
            yield name, os.path.join(SRC, name)


def main():
    symbols = []
    types = set()
    instance = []
    unresolved = 0

    files = list(iter_cs())
    for name, path in files:
        text = open(path, encoding="utf-8", errors="replace").read()
        lines = text.splitlines()
        for m in TYPE_BY_NAME.finditer(text):
            types.add(m.group(1))

        assigns = []  # (lineno, var, type)
        for lineno, line in enumerate(lines, 1):
            for m in VAR_ASSIGN.finditer(line):
                assigns.append((lineno, m.group(1), m.group(2)))
            for m in VAR_REQUIRE.finditer(line):
                assigns.append((lineno, m.group(1), m.group(3)))
            for m in VAR_TYPEOF.finditer(line):
                assigns.append((lineno, m.group(1), m.group(2)))

        def resolve(expr, lineno):
            best = None
            for ln, var, typ in assigns:
                if var == expr and ln <= lineno:
                    best = typ
            return best

        for lineno, line in enumerate(lines, 1):
            for m in MEMBER.finditer(line):
                kind, expr, member = m.group(1), m.group(2), m.group(3)
                resolved = resolve(expr, lineno)
                if resolved is None:
                    tm = TYPEOF.search(line)
                    if tm and tm.group(1) == expr:
                        resolved = tm.group(1)
                if resolved is None and expr == "AccessTools.TypeByName":
                    # 内联 AccessTools.Field(AccessTools.TypeByName("X"), "y")
                    im = TYPE_BY_NAME.search(line)
                    if im:
                        resolved = im.group(1)
                if resolved is None:
                    unresolved += 1
                symbols.append({
                    "file": name, "line": lineno, "kind": kind,
                    "typeExpr": expr, "resolvedType": resolved, "member": member or "",
                })
            for m in DECLARED_ALL.finditer(line):
                expr = m.group(1)
                symbols.append({
                    "file": name, "line": lineno, "kind": "GetDeclaredMethods",
                    "typeExpr": expr, "resolvedType": resolve(expr, lineno), "member": "*",
                })
            for m in INSTANCE.finditer(line):
                instance.append({"file": name, "line": lineno,
                                 "kind": m.group(1), "member": m.group(2)})
            # 直接 .NET 反射（Type.GetField/GetProperty/GetMethod），与 AccessTools 口径合并
            for m in DOTNET_MEMBER.finditer(line):
                var, kind, member = m.group(1), m.group(2), m.group(3)
                if var in ("floor", "levelData", "controller", "component", "vfx", "lm"):
                    continue  # 实例对象上的成员，由 INSTANCE 口径记录
                resolved = resolve(var, lineno)
                symbols.append({
                    "file": name, "line": lineno, "kind": kind,
                    "typeExpr": var, "resolvedType": resolved, "member": member,
                })
            # RequireField / RequireProperty / RequireMethod → 硬要求（缺失会让 Initialize 抛异常）
            for m in REQUIRE_MEMBER.finditer(line):
                kind, var, member = m.group(1), m.group(2), m.group(3)
                symbols.append({
                    "file": name, "line": lineno, "kind": kind,
                    "typeExpr": var, "resolvedType": resolve(var, lineno), "member": member,
                    "hard": True,
                })

    pairs = set()
    for s in symbols:
        if s["resolvedType"] and s["member"]:
            pairs.add((s["resolvedType"], s["kind"], s["member"]))
    inst_pairs = set((i["kind"], i["member"]) for i in instance)

    data = {
        "symbols": symbols,
        "types": sorted(types),
        "instance": instance,
        "distinctMemberTargets": sorted([list(p) for p in pairs]),
        "distinctInstanceTargets": sorted([list(p) for p in inst_pairs]),
    }
    with open(OUT + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    os.replace(OUT + ".tmp", OUT)

    kinds = {}
    for s in symbols:
        kinds[s["kind"]] = kinds.get(s["kind"], 0) + 1
    print("源文件: %d" % len(files))
    print("AccessTools.TypeByName 唯一类型: %d" % len(types))
    print("AccessTools 成员引用（原始出现）: %d  %s" % (len(symbols), kinds))
    print("其中无法归因: %d" % unresolved)
    print("去重后「类型+成员」审计点: %d" % len(pairs))
    print("实例反射去重: %d" % len(inst_pairs))


if __name__ == "__main__":
    main()
