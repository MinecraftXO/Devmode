using System;
using System.Collections.Generic;
using ADOFAIMemorySwitches;

// PlanetRange 的离线自测：区间语法解析 + 「每格目标球数」映射（覆盖 spec 的边界情况）。
// 跑法：dotnet run -c Release -- --planetrange-selftest
internal static class PlanetRangeTest
{
    private static int failures;

    internal static int Run()
    {
        Console.OutputEncoding = System.Text.Encoding.UTF8;
        failures = 0;

        // ---------------- 语法解析 ----------------
        Check("空输入 → null（按整谱处理）", PlanetRange.Parse(null, 3, out _) == null);
        Check("纯空白 → null（按整谱处理）", PlanetRange.Parse("   ", 3, out _) == null);

        string note;
        List<PlanetRange.Range> r = PlanetRange.Parse("1:100:3", 3, out note);
        Check("1:100:3 → 一段 {1,100,3}",
            r != null && r.Count == 1 && r[0].Start == 1 && r[0].End == 100 && r[0].Planets == 3 && note == "");

        r = PlanetRange.Parse("50::", 3, out note);
        Check("50:: → {50,到末,目标球数}",
            r != null && r.Count == 1 && r[0].Start == 50 && r[0].End == 0 && r[0].Planets == 3);

        r = PlanetRange.Parse(":100:3", 3, out note);
        Check(":100:3 → {1,100,3}",
            r != null && r.Count == 1 && r[0].Start == 1 && r[0].End == 100 && r[0].Planets == 3);

        r = PlanetRange.Parse("80", 4, out note);
        Check("80 → {80,到末,目标球数 4}",
            r != null && r.Count == 1 && r[0].Start == 80 && r[0].End == 0 && r[0].Planets == 4);

        r = PlanetRange.Parse("1:50:3, 60:120:4", 3, out note);
        Check("两段解析（逗号 + 空格分隔）",
            r != null && r.Count == 2 && r[0].Planets == 3
            && r[1].Start == 60 && r[1].End == 120 && r[1].Planets == 4);

        r = PlanetRange.Parse("abc", 3, out note);
        Check("非法段 → null 且给出提示", r == null && note.Length > 0);

        r = PlanetRange.Parse("1:100:9", 3, out note);
        Check("球数越界（9）→ null 且给出提示", r == null && note.Length > 0);

        r = PlanetRange.Parse("0:10:3", 3, out note);
        Check("起点 0 → null 且给出提示", r == null && note.Length > 0);

        r = PlanetRange.Parse("1:50:3;abc;70::", 3, out note);
        Check("混入非法段 → 保留可解析的两段并给出提示", r != null && r.Count == 2 && note.Length > 0);

        // ---------------- 每格目标球数 ----------------
        int[] from = Fill(200, 2);
        bool[] inRange;

        int[] to = PlanetRange.BuildTargets(from, 200, 3, null, out inRange);
        Check("整谱转换：第 1..200 格全是 3、第 0 格保持起始球数", All(to, 1, 200, 3) && to[0] == 2);
        Check("整谱转换：inRange 全 true", !AnyFalse(inRange, 0, 200));

        r = PlanetRange.Parse("1:100:3", 3, out note);
        to = PlanetRange.BuildTargets(from, 200, 3, r, out inRange);
        Check("区间内 1..100 = 3", All(to, 1, 100, 3));
        Check("区间外 101..200 原样保持 2", All(to, 101, 200, 2));
        Check("inRange 只在 1..100", !AnyFalse(inRange, 1, 100) && !AnyTrue(inRange, 101, 200));

        r = PlanetRange.Parse("50::", 3, out note);
        to = PlanetRange.BuildTargets(from, 200, 3, r, out inRange);
        Check("50:: → 1..49 保持 2、50..200 = 3", All(to, 1, 49, 2) && All(to, 50, 200, 3));

        r = PlanetRange.Parse("1:100:3, 50:150:4", 3, out note);
        to = PlanetRange.BuildTargets(from, 200, 3, r, out inRange);
        Check("叠加：后者覆盖前者 → 1..49=3 / 50..150=4 / 151..200=2",
            All(to, 1, 49, 3) && All(to, 50, 150, 4) && All(to, 151, 200, 2));

        int[] one = Fill(1, 2);
        r = PlanetRange.Parse("1::", 3, out note);
        to = PlanetRange.BuildTargets(one, 1, 3, r, out inRange);
        Check("边界：单格谱 1:: → 第 1 格 = 3", to.Length == 2 && to[1] == 3);

        r = PlanetRange.Parse("190:999:3", 3, out note);
        to = PlanetRange.BuildTargets(from, 200, 3, r, out inRange);
        Check("边界：区间越过末格 → 夹紧到 200", All(to, 190, 200, 3) && to[189] == 2);

        int[] bumpy = new int[201];
        for (int i = 0; i <= 200; i++)
        {
            bumpy[i] = i < 60 ? 2 : 4;
        }

        r = PlanetRange.Parse("100:150:3", 3, out note);
        to = PlanetRange.BuildTargets(bumpy, 200, 3, r, out inRange);
        Check("边界：区间跨越已有的 MultiPlanet（60 格起是 4 球）→ 区间外原样保持",
            All(to, 1, 59, 2) && All(to, 60, 99, 4) && All(to, 100, 150, 3) && All(to, 151, 200, 4));

        to = PlanetRange.BuildTargets(from, 200, 3, new List<PlanetRange.Range>(), out inRange);
        Check("空列表 = 整谱转换", All(to, 1, 200, 3));

        Console.WriteLine(failures == 0 ? "ALL PASS" : ("FAILURES = " + failures));
        return failures == 0 ? 0 : 1;
    }

    private static int[] Fill(int n, int v)
    {
        int[] a = new int[n + 1];
        for (int i = 0; i <= n; i++)
        {
            a[i] = v;
        }

        return a;
    }

    private static bool All(int[] a, int lo, int hi, int v)
    {
        for (int i = lo; i <= hi; i++)
        {
            if (a[i] != v)
            {
                return false;
            }
        }

        return true;
    }

    private static bool AnyFalse(bool[] a, int lo, int hi)
    {
        for (int i = lo; i <= hi; i++)
        {
            if (!a[i])
            {
                return true;
            }
        }

        return false;
    }

    private static bool AnyTrue(bool[] a, int lo, int hi)
    {
        for (int i = lo; i <= hi; i++)
        {
            if (a[i])
            {
                return true;
            }
        }

        return false;
    }

    private static void Check(string name, bool condition)
    {
        if (!condition)
        {
            failures++;
        }

        Console.WriteLine((condition ? "PASS  " : "FAIL  ") + name);
    }
}
