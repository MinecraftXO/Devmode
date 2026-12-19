using System;

namespace ADOFAIMemorySwitches
{
    internal static class LevelJsonArrayAppender
    {
        internal static string Append(string json, string propertyName, string entries)
        {
            if (string.IsNullOrWhiteSpace(entries))
                return json;

            int key = json.IndexOf("\"" + propertyName + "\"", StringComparison.Ordinal);
            if (key < 0)
                throw new InvalidOperationException("谱面 JSON 未找到数组：" + propertyName);

            int start = json.IndexOf('[', key + propertyName.Length + 2);
            if (start < 0)
                throw new InvalidOperationException("谱面 JSON 数组格式无效：" + propertyName);

            int end = FindArrayEnd(json, start);
            string existing = json.Substring(start + 1, end - start - 1).Trim();
            string content = string.IsNullOrEmpty(existing) ? entries : existing + "," + entries;
            return json.Substring(0, start + 1) + content + json.Substring(end);
        }

        // v2.50.102：判断顶层某个数组里到底有没有元素。
        // 用途：官谱提取前先问「这份谱面自己带不带 decorations」—— 带了就说明装饰是数据驱动的，
        // 再往里追加「场景照片装饰」只会把编辑器 UI（选中框 / 玩家气泡 / 粒子预览）糊在原装饰上。
        // 判据只看括号之间有没有东西，不解析 JSON：`"decorations":[]` 与缺键同样算「没有」。
        internal static bool HasEntries(string json, string propertyName)
        {
            if (string.IsNullOrEmpty(json) || string.IsNullOrEmpty(propertyName))
                return false;

            int key = json.IndexOf("\"" + propertyName + "\"", StringComparison.Ordinal);
            if (key < 0)
                return false;

            int start = json.IndexOf('[', key + propertyName.Length + 2);
            if (start < 0)
                return false;

            int end;
            try
            {
                end = FindArrayEnd(json, start);
            }
            catch (InvalidOperationException)
            {
                return false;
            }

            return !string.IsNullOrWhiteSpace(json.Substring(start + 1, end - start - 1));
        }

        private static int FindArrayEnd(string json, int start)
        {
            int depth = 0;
            bool quoted = false;
            bool escaped = false;
            for (int index = start; index < json.Length; index++)
            {
                char value = json[index];
                if (quoted)
                {
                    if (escaped)
                        escaped = false;
                    else if (value == '\\')
                        escaped = true;
                    else if (value == '\"')
                        quoted = false;
                    continue;
                }
                if (value == '\"')
                {
                    quoted = true;
                    continue;
                }
                if (value == '[')
                    depth++;
                else if (value == ']' && --depth == 0)
                    return index;
            }
            throw new InvalidOperationException("谱面 JSON 数组未闭合。");
        }
    }
}