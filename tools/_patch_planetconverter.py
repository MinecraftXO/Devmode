# -*- coding: utf-8 -*-
"""一次性补丁：把上一批编辑里丢失的 5 处改动写回 PlanetConverter.cs。
每处都断言「恰好命中 1 次」，任何一处不命中就整体不写盘。"""
import io, os, sys

PATH = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\src\PlanetConverter.cs"

R1_OLD = """using System;
using System.Collections;
using System.Collections.Generic;

namespace ADOFAIMemorySwitches"""
R1_NEW = """using System;
using System.Collections;
using System.Collections.Generic;
using System.Text;

namespace ADOFAIMemorySwitches"""

R2_OLD = """        internal sealed class Result
        {
            internal bool Ok;
            internal string Message;
            internal int ConvertedFloors;
            internal int InsertedEvents;
            internal int RemovedEvents;
        }"""
R2_NEW = """        internal sealed class Result
        {
            internal bool Ok;
            internal string Message;
            internal int ConvertedFloors;      // 真正改了球数的格数（区间外不算）
            internal int TotalFloors;          // 全谱格数
            internal int InsertedEvents;
            internal int RemovedEvents;
            internal int Midspins;             // 源谱里的中旋格数
            internal int SpecialTurns;         // 源谱里非 90° 整数倍的转角（60° 类特殊处理）
            internal int SnappedAngles;        // 实际被吸附回网格的处数
            internal int ScaledRepeats;        // 换算过间距的重复事件数
            internal string RangeNote = string.Empty;
            internal int PotentialDuplicates;  // 完全重合的格（轨道重复）
            internal int PotentialTangles;     // 近距缠绕
            internal string OverlapFloors = string.Empty;
        }"""

R3_OLD = """        internal static Result Convert(object levelData, int fromPlanets, int toPlanets, bool snapToLattice, bool preserveRepeats)
        {
            Result result = new Result();"""
R3_NEW = """        internal static Result Convert(object levelData, int fromPlanets, int toPlanets, bool snapToLattice, bool preserveRepeats)
        {
            return Convert(levelData, fromPlanets, toPlanets, snapToLattice, preserveRepeats, null);
        }

        // ranges：区间转换（见 PlanetRange）；null / 空 = 整谱转换，与参考工具行为一致。
        internal static Result Convert(object levelData, int fromPlanets, int toPlanets, bool snapToLattice,
            bool preserveRepeats, List<PlanetRange.Range> ranges)
        {
            Result result = new Result();"""

R4_OLD = """            private readonly bool snapToLattice;
            private readonly bool preserveRepeats;
            private int snappedAngles;
            private int scaledRepeats;

            internal Session(List<float> angleData, IList events, int fromPlanets, int toPlanets, bool snapToLattice, bool preserveRepeats)
            {
                this.angleData = angleData;
                this.events = events;
                this.length = angleData.Count;
                this.fromPlanets = fromPlanets;
                this.toPlanets = toPlanets;
                this.snapToLattice = snapToLattice;
                this.preserveRepeats = preserveRepeats;
            }"""
R4_NEW = """            private readonly bool snapToLattice;
            private readonly bool preserveRepeats;
            private readonly List<PlanetRange.Range> ranges;
            private bool[] inRange;
            private int snappedAngles;
            private int scaledRepeats;
            private int midspins;
            private int specialTurns;

            internal Session(List<float> angleData, IList events, int fromPlanets, int toPlanets, bool snapToLattice,
                bool preserveRepeats, List<PlanetRange.Range> ranges)
            {
                this.angleData = angleData;
                this.events = events;
                this.length = angleData.Count;
                this.fromPlanets = fromPlanets;
                this.toPlanets = toPlanets;
                this.snapToLattice = snapToLattice;
                this.preserveRepeats = preserveRepeats;
                this.ranges = ranges;
            }"""

R5_OLD = """                    if (!IsMultiplierSpeed(speedType))
                    {
                        continue;
                    }

                    if (Math.Abs(GameBindings.GetActionDouble(action, "bpmMultiplier", 1.0) - 1.0) < 1e-9)
                    {
                        toRemove.Add(action);
                    }"""
R5_NEW = """                    if (!IsMultiplierSpeed(speedType))
                    {
                        continue;
                    }

                    int speedFloor = GameBindings.GetActionFloor(action);
                    if (inRange != null && (speedFloor < 0 || speedFloor > length || !inRange[speedFloor]))
                    {
                        continue;
                    }

                    if (Math.Abs(GameBindings.GetActionDouble(action, "bpmMultiplier", 1.0) - 1.0) < 1e-9)
                    {
                        toRemove.Add(action);
                    }"""

PAIRS = [("R1 using System.Text", R1_OLD, R1_NEW),
         ("R2 Result 字段", R2_OLD, R2_NEW),
         ("R3 六参 Convert 重载", R3_OLD, R3_NEW),
         ("R4 Session 字段与构造函数", R4_OLD, R4_NEW),
         ("R5 CleanupEvents 的 SetSpeed 区间保护", R5_OLD, R5_NEW)]

with io.open(PATH, "r", encoding="utf-8-sig") as fh:
    text = fh.read()

out = []
ok = True
for name, old, new in PAIRS:
    n = text.count(old)
    if n != 1:
        out.append("FAIL %-34s 命中 %d 次（应为 1）" % (name, n))
        ok = False
        continue
    text = text.replace(old, new, 1)
    out.append("ok   %-34s 已替换" % name)

if not ok:
    out.append("有不命中项 → 不写盘")
else:
    with io.open(PATH, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    out.append("已写盘：%s（%d 字符）" % (PATH, len(text)))

res = "\n".join(out)
io.open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_patch_pc_log.txt", "w", encoding="utf-8").write(res)
print(res.encode("utf-8", "replace").decode("ascii", "replace"))
