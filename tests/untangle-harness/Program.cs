using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using System.Text.Json.Nodes;
using ADOFAIMemorySwitches;

// 离线对拍宿主：直接调用模组里的 LevelUntangler（同一份源码），跑真实谱面。
// 用途：与 tools/untangle.py 逐格对拍（--protect 关闭时应当完全一致），
// 以及单独验证「事件不能被遮住」这条约束的效果（--protect 打开）。
//
// 用法：
//   dotnet run -c Release -- <转换后.adofai> [原谱.adofai] [输出.adofai]
//        [--protect] [--exclude-movecamera] [--budget 秒] [--crowd 0.95] [--clearance 1.0]
//        [--maxedits 120] [--planets 3]
//   也可以用 --ref <原谱> / --out <输出> 指定（位置参数写 - 表示"无"）。
//   <输出>.angles.txt 始终写出（每行一个角度，全精度），供对拍脚本比对。
internal static class Program
{
    private static int Main(string[] args)
    {
        if (args.Length > 0 && args[0] == "--planetrange-selftest")
        {
            return PlanetRangeTest.Run();
        }

        string input = null;
        string refPath = null;
        string outPath = null;
        bool protect = false;
        bool excludeMoveCamera = false;
        double budget = 600.0;
        float crowd = 0.95f;
        float clearance = 1.0f;
        int maxEdits = 120;
        int plateau = 25;
        int planets = 3;
        double weight = 20.0;
        bool mirrorOnly = false;

        int positional = 0;
        for (int i = 0; i < args.Length; i++)
        {
            string a = args[i];
            if (a == "--protect") { protect = true; continue; }
            if (a == "--exclude-movecamera") { excludeMoveCamera = true; continue; }
            if (a == "--mirror-only") { mirrorOnly = true; continue; }
            if (a == "--budget") { budget = double.Parse(args[++i], CultureInfo.InvariantCulture); continue; }
            if (a == "--crowd") { crowd = float.Parse(args[++i], CultureInfo.InvariantCulture); continue; }
            if (a == "--clearance") { clearance = float.Parse(args[++i], CultureInfo.InvariantCulture); continue; }
            if (a == "--maxedits") { maxEdits = int.Parse(args[++i], CultureInfo.InvariantCulture); continue; }
            if (a == "--plateau") { plateau = int.Parse(args[++i], CultureInfo.InvariantCulture); continue; }
            if (a == "--weight") { weight = double.Parse(args[++i], CultureInfo.InvariantCulture); continue; }
            if (a == "--planets") { planets = int.Parse(args[++i], CultureInfo.InvariantCulture); continue; }
            if (a == "--ref") { refPath = Normalize(args[++i]); continue; }
            if (a == "--out") { outPath = Normalize(args[++i]); continue; }
            // 「-」是「此项没有」的占位符，仍然占一个位置参数槽位，不能当开关吞掉。
            if (a != "-" && a.StartsWith("-", StringComparison.Ordinal)) { continue; }
            positional++;
            if (positional == 1) { input = a; }
            else if (positional == 2) { refPath = Normalize(a); }
            else if (positional == 3) { outPath = Normalize(a); }
        }

        if (string.IsNullOrEmpty(input))
        {
            Console.WriteLine("usage: untangle-harness <converted.adofai> [ref.adofai|-] [out.adofai|-] [--protect] [--exclude-movecamera] [--budget N] [--crowd X] [--clearance Y] [--maxedits N] [--planets N]");
            return 2;
        }

        Console.OutputEncoding = Encoding.UTF8;
        JsonNode root = JsonNode.Parse(File.ReadAllText(input));
        float[] angles = ReadAngles(root);

        bool[] events = new bool[angles.Length];
        JsonArray actions = root["actions"] as JsonArray;
        int actionCount = 0;
        int eventFloorCount = 0;
        if (actions != null)
        {
            foreach (JsonNode node in actions)
            {
                JsonObject action = node as JsonObject;
                if (action == null) { continue; }
                string type = action["eventType"] != null ? action["eventType"].GetValue<string>() : "";
                if (excludeMoveCamera && type == "MoveCamera") { continue; }
                int floor = action["floor"] != null ? action["floor"].GetValue<int>() : -1;
                if (floor < 0 || floor >= events.Length) { continue; }
                actionCount++;
                if (!events[floor]) { events[floor] = true; eventFloorCount++; }
            }
        }

        LevelUntangler.Options options = new LevelUntangler.Options
        {
            Planets = planets,
            Crowd = crowd,
            EventClearance = clearance,
            ProtectEvents = protect,
            TimeBudgetSeconds = budget,
            MaxEdits = maxEdits,
            PlateauPatience = plateau,
            EventWeight = weight,
            MirrorOnly = mirrorOnly,
        };

        DateTime t0 = DateTime.UtcNow;
        LevelUntangler.Result result = LevelUntangler.Solve(angles, events, options);
        double wall = (DateTime.UtcNow - t0).TotalSeconds;

        Console.WriteLine("input        : " + input);
        Console.WriteLine("ref(ignored) : " + (refPath ?? "(none)"));
        Console.WriteLine("tiles        : " + angles.Length);
        Console.WriteLine("actions      : " + actionCount + "  eventFloors=" + eventFloorCount + "  protect=" + protect + "  excludeMoveCamera=" + excludeMoveCamera);
        Console.WriteLine("ok           : " + result.Ok);
        Console.WriteLine("message      : " + result.Message);
        Console.WriteLine("tangles      : " + result.TanglesBefore + " -> " + result.TanglesAfter);
        Console.WriteLine("overlaps     : " + result.OverlapsBefore + " -> " + result.OverlapsAfter);
        Console.WriteLine("bounds       : " + result.WidthBefore.ToString("0.0") + "x" + result.HeightBefore.ToString("0.0")
            + " -> " + result.WidthAfter.ToString("0.0") + "x" + result.HeightAfter.ToString("0.0"));
        Console.WriteLine("density      : " + result.DensityBefore.ToString("0.00") + "% -> " + result.DensityAfter.ToString("0.00") + "%");
        Console.WriteLine("edits        : " + result.EditsCount + "  " + result.EditsSummary
            + "  (治挤 " + result.TangleEdits + " + 让事件 " + result.EventEdits + ")");
        Console.WriteLine("editLog      : " + result.EditLog);
        Console.WriteLine("seconds      : " + result.Seconds.ToString("0.000") + " (wall " + wall.ToString("0.000") + ")  budgetExhausted=" + result.BudgetExhausted);

        float[] outAngles = result.Angles ?? angles;
        string anglesFile = (string.IsNullOrEmpty(outPath) ? input + ".out" : outPath) + ".angles.txt";
        StringBuilder sb = new StringBuilder();
        foreach (float v in outAngles)
        {
            sb.Append(v.ToString("R", CultureInfo.InvariantCulture)).Append('\n');
        }

        File.WriteAllText(anglesFile, sb.ToString(), new UTF8Encoding(false));
        Console.WriteLine("anglesOut    : " + anglesFile);

        if (!string.IsNullOrEmpty(outPath) && result.Angles != null)
        {
            int n = angles.Length;
            for (int i = 0; i < n; i++)
            {
                root["angleData"][i] = JsonValue.Create(Math.Round(outAngles[i], 2));
            }

            File.WriteAllText(outPath, root.ToJsonString(new System.Text.Json.JsonSerializerOptions { WriteIndented = false }), new UTF8Encoding(false));
            Console.WriteLine("jsonOut      : " + outPath);
        }

        return 0;
    }

    private static string Normalize(string value)
    {
        return string.IsNullOrEmpty(value) || value == "-" ? null : value;
    }

    private static float[] ReadAngles(JsonNode root)
    {
        JsonArray array = root["angleData"] as JsonArray;
        if (array == null)
        {
            throw new InvalidOperationException("该谱面没有 angleData");
        }

        float[] angles = new float[array.Count];
        for (int i = 0; i < array.Count; i++)
        {
            angles[i] = array[i].GetValue<float>();
        }

        return angles;
    }
}
