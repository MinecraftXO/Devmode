# -*- coding: utf-8 -*-
"""2.9.8 兼容层补丁（一次性，可重复执行：每次都基于当前文件内容做断言）。

只做「缺失/改种类」的最小改动，不动任何业务逻辑：
  1. ADOBase.loader / scrLoader.LoadScene  -> 回退 ADOBase.LoadScene(String)（2.9.8 唯一入口）
  2. PauseMenu.<>c__DisplayClass111_0      -> 按特征查找闭包类（各版本序号不同）
  3. scrConductor.song3                    -> 可选（2.9.8 只有 song/song2）
  4. scrCamera.instance / scrController.planetarySystem -> 字段与属性都认
  5. scnLevelSelect.PlanetLandedOnFloor    -> 目标缺失时跳过补丁（Harmony Prepare）
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
EDITS = []


def repl(path, old, new):
    EDITS.append((os.path.join(SRC, path), old, new))


# ---------------- GameBindings.cs ----------------
repl("GameBindings.cs",
     "        private static PropertyInfo loaderProperty;\n"
     "        private static MethodInfo loaderLoadScene;",
     "        private static PropertyInfo loaderProperty;\n"
     "        private static MethodInfo loaderLoadScene;\n"
     "        // 2.9.8：没有 ADOBase.loader / scrLoader.LoadScene，切场景走 ADOBase.LoadScene(String) 静态方法。\n"
     "        private static MethodInfo adoBaseLoadScene;")

repl("GameBindings.cs",
     'Type chooseCallbackType = RequireNestedType(pauseMenuType, "<>c__DisplayClass111_0");',
     "Type chooseCallbackType = FindChooseCallbackType(pauseMenuType);")

repl("GameBindings.cs",
     '            loaderProperty = RequireProperty(adoBaseType, "loader");\n'
     '            loaderLoadScene = RequireMethod(loaderType, "LoadScene", typeof(string));',
     "            // 3.x：ADOBase.loader（静态属性）+ scrLoader.LoadScene(String)\n"
     "            // 2.9.8：两者都没有，切场景是 ADOBase.LoadScene(String) 静态方法 —— 两侧都探测。\n"
     '            loaderProperty = AccessTools.Property(adoBaseType, "loader");\n'
     '            loaderLoadScene = AccessTools.Method(loaderType, "LoadScene", new[] { typeof(string) });\n'
     '            adoBaseLoadScene = AccessTools.Method(adoBaseType, "LoadScene", new[] { typeof(string) });\n'
     "            if ((loaderProperty == null || loaderLoadScene == null) && adoBaseLoadScene == null)\n"
     "            {\n"
     '                throw new MissingMemberException(adoBaseType.FullName, "loader / LoadScene");\n'
     "            }")

repl("GameBindings.cs",
     "            conductorSongSources = new[]\n"
     "            {\n"
     '                RequireField(conductorType, "song"),\n'
     '                RequireField(conductorType, "song2"),\n'
     '                RequireField(conductorType, "song3")\n'
     "            };",
     "            // song3 是 3.x 才有的第三音轨，2.9.8 只有 song / song2 —— 缺的跳过，不让整块绑定抛异常。\n"
     "            var songSources = new List<FieldInfo>();\n"
     '            foreach (string songFieldName in new[] { "song", "song2", "song3" })\n'
     "            {\n"
     "                FieldInfo songField = AccessTools.Field(conductorType, songFieldName);\n"
     "                if (songField != null)\n"
     "                {\n"
     "                    songSources.Add(songField);\n"
     "                }\n"
     "            }\n"
     "            if (songSources.Count == 0)\n"
     "            {\n"
     '                throw new MissingFieldException(conductorType.FullName, "song");\n'
     "            }\n"
     "            conductorSongSources = songSources.ToArray();")

repl("GameBindings.cs",
     "        internal static void LoadScene(string sceneName)\n"
     "        {\n"
     "            object loader = loaderProperty.GetValue(null, null);\n"
     "            if (loader == null)\n"
     "            {\n"
     '                throw new InvalidOperationException("游戏场景加载器尚未就绪。");\n'
     "            }\n"
     "\n"
     "            loaderLoadScene.Invoke(loader, new object[] { sceneName });\n"
     "        }",
     "        internal static void LoadScene(string sceneName)\n"
     "        {\n"
     "            if (loaderProperty != null && loaderLoadScene != null)\n"
     "            {\n"
     "                object loader = loaderProperty.GetValue(null, null);\n"
     "                if (loader == null)\n"
     "                {\n"
     '                    throw new InvalidOperationException("游戏场景加载器尚未就绪。");\n'
     "                }\n"
     "\n"
     "                loaderLoadScene.Invoke(loader, new object[] { sceneName });\n"
     "                return;\n"
     "            }\n"
     "\n"
     "            if (adoBaseLoadScene != null)\n"
     "            {\n"
     "                adoBaseLoadScene.Invoke(null, new object[] { sceneName });\n"
     "                return;\n"
     "            }\n"
     "\n"
     '            throw new InvalidOperationException("当前游戏版本没有可用的场景加载入口。");\n'
     "        }")

repl("GameBindings.cs",
     'object camera = cameraType == null ? null : AccessTools.Property(cameraType, "instance")?.GetValue(null, null);',
     "object camera = GetStaticMemberValue(cameraType, \"instance\");")

repl("GameBindings.cs",
     "        private static Type RequireNestedType(Type declaringType, string name)",
     "        // 成员口径跨版本会变（3.x 把若干静态字段改成了属性）⇒ 字段/属性都认。\n"
     "        internal static object GetMemberValue(MemberInfo member, object instance)\n"
     "        {\n"
     "            if (member is PropertyInfo property)\n"
     "            {\n"
     "                return property.GetValue(instance, null);\n"
     "            }\n"
     "\n"
     "            if (member is FieldInfo field)\n"
     "            {\n"
     "                return field.GetValue(instance);\n"
     "            }\n"
     "\n"
     "            return null;\n"
     "        }\n"
     "\n"
     "        internal static object GetStaticMemberValue(Type type, string name)\n"
     "        {\n"
     "            if (type == null)\n"
     "            {\n"
     "                return null;\n"
     "            }\n"
     "\n"
     "            PropertyInfo property = type.GetProperty(name, BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);\n"
     "            if (property != null)\n"
     "            {\n"
     "                return property.GetValue(null, null);\n"
     "            }\n"
     "\n"
     "            FieldInfo field = type.GetField(name, BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static);\n"
     "            return field?.GetValue(null);\n"
     "        }\n"
     "\n"
     "        internal static MemberInfo GetMember(Type type, string name)\n"
     "        {\n"
     "            if (type == null)\n"
     "            {\n"
     "                return null;\n"
     "            }\n"
     "\n"
     "            MemberInfo property = AccessTools.Property(type, name);\n"
     "            if (property != null)\n"
     "            {\n"
     "                return property;\n"
     "            }\n"
     "\n"
     "            return AccessTools.Field(type, name);\n"
     "        }\n"
     "\n"
     "        // 编译器生成的闭包类名带序号，各版本不同（3.4.0 = <>c__DisplayClass111_0，2.9.8 = <>c__DisplayClass124_0）\n"
     "        // ⇒ 按「有 <Choose>b__0 + buttonType + <>4__this」三个特征找，不认死名字。\n"
     "        internal static Type FindChooseCallbackType(Type pauseMenuType)\n"
     "        {\n"
     "            const BindingFlags All = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance;\n"
     "            foreach (Type nested in pauseMenuType.GetNestedTypes(BindingFlags.Public | BindingFlags.NonPublic))\n"
     "            {\n"
     '                if (nested.GetMethod("<Choose>b__0", All) == null)\n'
     "                {\n"
     "                    continue;\n"
     "                }\n"
     "\n"
     '                if (nested.GetField("buttonType", All) == null || nested.GetField("<>4__this", All) == null)\n'
     "                {\n"
     "                    continue;\n"
     "                }\n"
     "\n"
     "                return nested;\n"
     "            }\n"
     "\n"
     '            throw new MissingMemberException(pauseMenuType.FullName, "<>c__DisplayClass*_0 (Choose)");\n'
     "        }\n"
     "\n"
     "        private static Type RequireNestedType(Type declaringType, string name)")

# ---------------- CameraKeepInView.cs ----------------
repl("CameraKeepInView.cs",
     "        private static PropertyInfo cameraInstance;",
     "        private static MemberInfo cameraInstance;")
repl("CameraKeepInView.cs",
     'cameraInstance = cameraType.GetProperty("instance", BindingFlags.Public | BindingFlags.Static);',
     'cameraInstance = GameBindings.GetMember(cameraType, "instance");')
repl("CameraKeepInView.cs",
     "object camera = cameraInstance.GetValue(null, null);",
     "object camera = GameBindings.GetMemberValue(cameraInstance, null);")

# ---------------- GameplayOverrides.cs ----------------
repl("GameplayOverrides.cs",
     "        private static PropertyInfo planetarySystemProperty;",
     "        private static MemberInfo planetarySystemProperty;")
repl("GameplayOverrides.cs",
     'planetarySystemProperty = AccessTools.Property(controller, "planetarySystem");',
     'planetarySystemProperty = GameBindings.GetMember(controller, "planetarySystem");')
repl("GameplayOverrides.cs",
     "object system = controller == null ? null : planetarySystemProperty.GetValue(controller, null);",
     "object system = controller == null ? null : GameBindings.GetMemberValue(planetarySystemProperty, controller);")
repl("GameplayOverrides.cs",
     '                PropertyInfo planetarySystemProp = AccessTools.Property(playerOne.GetType(), "planetarySystem");\n'
     "                object planetarySystem = planetarySystemProp?.GetValue(playerOne, null);",
     '                MemberInfo planetarySystemMember = GameBindings.GetMember(playerOne.GetType(), "planetarySystem");\n'
     "                object planetarySystem = planetarySystemMember == null ? null : GameBindings.GetMemberValue(planetarySystemMember, playerOne);")

# ---------------- PracticeAndVisualTweaks.cs ----------------
repl("PracticeAndVisualTweaks.cs",
     "        private static PropertyInfo planetarySystemProperty;",
     "        private static MemberInfo planetarySystemProperty;")
repl("PracticeAndVisualTweaks.cs",
     'planetarySystemProperty = AccessTools.Property(scrControllerType, "planetarySystem");',
     'planetarySystemProperty = GameBindings.GetMember(scrControllerType, "planetarySystem");')
repl("PracticeAndVisualTweaks.cs",
     "object system = planetarySystemProperty.GetValue(controller, null);",
     "object system = GameBindings.GetMemberValue(planetarySystemProperty, controller);")

# ---------------- Patches.cs ----------------
repl("Patches.cs",
     '            return AccessTools.Method(levelSelect, "PlanetLandedOnFloor", new[] { planet, floor });\n'
     "        }",
     '            return AccessTools.Method(levelSelect, "PlanetLandedOnFloor", new[] { planet, floor });\n'
     "        }\n"
     "\n"
     "        // 2.9.8 没有 scnLevelSelect.PlanetLandedOnFloor（3.x 才引入）⇒ 目标缺失时跳过本补丁，\n"
     "        // 否则 PatchAll 会因 null 目标抛异常，连带整个模组加载失败。\n"
     "        private static bool Prepare() => TargetMethod() != null;")


def main():
    dry = "--dry" in sys.argv
    changed = {}
    for path, old, new in EDITS:
        text = open(path, encoding="utf-8").read()
        if new in text:
            print("SKIP (已是新版): %s :: %s" % (os.path.basename(path), new.splitlines()[0][:60]))
            continue
        if old not in text:
            print("FAIL (找不到原文): %s :: %s" % (os.path.basename(path), old.splitlines()[0][:70]))
            return 1
        if text.count(old) != 1:
            print("FAIL (匹配不唯一 %d): %s :: %s" % (text.count(old), os.path.basename(path), old[:60]))
            return 1
        if dry:
            print("OK (dry): %s" % os.path.basename(path))
            continue
        text = text.replace(old, new)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp, path)
        changed[path] = changed.get(path, 0) + 1

    for path, n in sorted(changed.items()):
        print("已改 %s：%d 处" % (os.path.basename(path), n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
