using System;
using System.Collections.Generic;
using UnityEngine;

namespace ADOFAIMemorySwitches
{
    internal sealed class UmmSceneExplorer : MonoBehaviour
    {
        private bool visible;
        internal bool Visible { get { return visible; } }
        private Vector2 scroll;
        private GameObject selected;
        private string search = string.Empty;
        private readonly List<GameObject> objects = new List<GameObject>();
        private float refreshAt;
        private float previousTimeScale = 1f;
        private int category;
        private GameObject hovered;
        private readonly Dictionary<Renderer, Color> highlighted = new Dictionary<Renderer, Color>();
        private readonly List<Renderer> hiddenFogRenderers = new List<Renderer>();
        private readonly List<Behaviour> hiddenFogBehaviours = new List<Behaviour>();
        private bool fogHidden;

        internal void Tick()
        {
            if (Input.GetKeyDown(KeyCode.F9)) SetVisible(!visible);
            if (Input.GetKeyDown(KeyCode.F8)) ToggleFog();
            if (visible && Input.GetKeyDown(KeyCode.Escape)) SetVisible(false);

        }

        private void ToggleFog()
        {
            if (fogHidden)
            {
                foreach (Renderer renderer in hiddenFogRenderers) if (renderer != null) renderer.enabled = true; hiddenFogBehaviours.Clear(); fogHidden = false;
                return;
            }
            string[] keywords = new string[] { "fog", "smoke", "mist", "haze", "blackhole", "black hole", "steam", "cloud" };
            foreach (Renderer renderer in FindObjectsOfType<Renderer>())
            {
                if (renderer == null || !MatchesFogName(renderer.gameObject, keywords)) continue;
                if (renderer.enabled) { hiddenFogRenderers.Add(renderer); renderer.enabled = false; }
            }
            foreach (Behaviour behaviour in FindObjectsOfType<Behaviour>())
            {
                if (behaviour == null || !behaviour.enabled || !MatchesFogName(behaviour.gameObject, keywords)) continue;
                string typeName = behaviour.GetType().Name;
                if (typeName.IndexOf("BlackHole", StringComparison.OrdinalIgnoreCase) >= 0 || typeName.IndexOf("Fog", StringComparison.OrdinalIgnoreCase) >= 0) { hiddenFogBehaviours.Add(behaviour); behaviour.enabled = false; }
            }
            fogHidden = true;
        }

        private static bool MatchesFogName(GameObject obj, string[] keywords)
        {
            if (obj == null) return false;
            string name = obj.name;
            foreach (string keyword in keywords) if (name.IndexOf(keyword, StringComparison.OrdinalIgnoreCase) >= 0) return true;
            return false;
        }

        private void Refresh()
        {
            refreshAt = Time.unscaledTime + 1f;
            objects.Clear();
            foreach (GameObject obj in FindObjectsOfType<GameObject>())
                if (obj != null && (string.IsNullOrEmpty(search) || obj.name.IndexOf(search, StringComparison.OrdinalIgnoreCase) >= 0)) objects.Add(obj);
            objects.Sort((a, b) => string.Compare(a.name, b.name, StringComparison.OrdinalIgnoreCase));
        }

        private void SetVisible(bool value)
        {
            if (visible == value) return;
            visible = value;
            // 不再 timeScale=0 冻结游戏：打开场景管理器时音乐/场景继续运行，只拦输入。
            if (visible) { Refresh(); }
            else { ApplyHoverHighlight(null); }
        }

        private void OnGUI()
        {
            if (!visible) return;
            GUI.depth = -5000;
            GUI.skin.label.fontSize = 18;
            GUI.skin.button.fontSize = 16;
            hovered = null;
            GUILayout.BeginArea(new Rect(18, 18, Screen.width - 36, Screen.height - 36), GUI.skin.window);
            GUILayout.Label("场景管理器（F9 开关）");
            GUILayout.BeginHorizontal();
            GUILayout.Label("功能", GUILayout.Width(45));
            if (GUILayout.Button("场景", category == 0 ? GUI.skin.button : GUI.skin.box, GUILayout.Width(90))) category = 0;
            if (GUILayout.Button("组件", category == 1 ? GUI.skin.button : GUI.skin.box, GUILayout.Width(90))) category = 1;
            if (GUILayout.Button("资源", category == 2 ? GUI.skin.button : GUI.skin.box, GUILayout.Width(90))) category = 2;
            if (GUILayout.Button("控制台", category == 3 ? GUI.skin.button : GUI.skin.box, GUILayout.Width(90))) category = 3;
            GUILayout.EndHorizontal();
            GUILayout.BeginHorizontal();
            GUILayout.Label("搜索", GUILayout.Width(45));
            string next = GUILayout.TextField(search ?? string.Empty);
            if (next != search) { search = next; Refresh(); }
            if (GUILayout.Button("刷新", GUILayout.Width(60))) Refresh();
            GUILayout.EndHorizontal();
            GUILayout.BeginHorizontal();
            GUILayout.BeginVertical(GUI.skin.box, GUILayout.Width(Mathf.Min(520f, Screen.width * 0.42f)));
            scroll = GUILayout.BeginScrollView(scroll);
            foreach (GameObject obj in objects)
            {
                // v2.50.54：objects 是快照，对象可能在刷新后销毁（切场景 / 提取清理 / 撤销）——
                // 不判空就对着已销毁引用调 activeSelf，每帧抛 NRE 刷屏 Player.log（实测一次会话刷了 900+ 行）。
                if (obj == null)
                    continue;
                GUILayout.BeginHorizontal();
                bool show = GUILayout.Toggle(obj.activeSelf, GUIContent.none, GUILayout.Width(26));
                if (show != obj.activeSelf)
                {
                    obj.SetActive(show);
                    // 开关要留痕：场景管理器里误关关键对象（相机/背景/岛容器）会让画面黑掉，且不重载场景不恢复。
                    Main.LogDev("[场景管理器] " + (show ? "启用对象 " : "禁用对象 ") + obj.name);
                }
                GUI.color = obj == selected ? Color.cyan : Color.white;
                if (GUILayout.Button(obj.name, GUI.skin.button)) selected = obj;
                Rect itemRect = GUILayoutUtility.GetLastRect();
                if (Event.current.type == EventType.Repaint && itemRect.Contains(Event.current.mousePosition)) hovered = obj;
                GUI.color = Color.white;
                GUILayout.EndHorizontal();
            }
            GUI.color = Color.white;
            GUILayout.EndScrollView();
            GUILayout.EndVertical();
            GUILayout.Space(12f);
            GUILayout.BeginVertical(GUI.skin.box, GUILayout.ExpandWidth(true));
            if (selected == null) GUILayout.Label("选择一个对象查看属性");
            else if (category == 1) DrawComponents(selected);
            else if (category == 2) DrawResources(selected);
            else if (category == 3) DrawConsole();
            else DrawInspector(selected);
            GUILayout.EndVertical();
            GUILayout.EndHorizontal();
            if (GUILayout.Button("关闭并继续游戏")) SetVisible(false);
            ApplyHoverHighlight(hovered);
            GUILayout.EndArea();
        }

        private static void DrawComponents(GameObject obj)
        {
            GUILayout.Label("组件：" + obj.name);
            Component[] components = obj.GetComponents<Component>();
            foreach (Component component in components)
            {                if (component == null) continue;                Behaviour behaviour = component as Behaviour;                if (behaviour != null) behaviour.enabled = GUILayout.Toggle(behaviour.enabled, component.GetType().Name);                else                {                    Renderer renderer = component as Renderer;                    if (renderer != null) renderer.enabled = GUILayout.Toggle(renderer.enabled, component.GetType().Name);                    else GUILayout.Label(component.GetType().Name);                }            }
        }

        private static void DrawResources(GameObject obj)
        {
            GUILayout.Label("资源：" + obj.name);
            Renderer[] renderers = obj.GetComponentsInChildren<Renderer>(true);
            GUILayout.Label("渲染器数量：" + renderers.Length);
            foreach (Renderer renderer in renderers)
            {
                if (renderer == null) continue;
                renderer.enabled = GUILayout.Toggle(renderer.enabled, renderer.GetType().Name + " / " + renderer.gameObject.name);
            }
        }

        private static void DrawConsole()
        {
            GUILayout.Label("控制台");
            GUILayout.Label("场景管理器已暂停游戏时间。按 F9 或 Esc 关闭窗口并继续。");
            GUILayout.Label("F8：隐藏/恢复当前场景雾效");
        }

        private void ApplyHoverHighlight(GameObject target)
        {
            foreach (KeyValuePair<Renderer, Color> pair in highlighted)
            {
                if (pair.Key != null && pair.Key.material != null)
                    pair.Key.material.color = pair.Value;
            }
            highlighted.Clear();
            if (target == null) return;
            foreach (Renderer renderer in target.GetComponentsInChildren<Renderer>(true))
            {
                if (renderer == null || renderer.material == null) continue;
                highlighted[renderer] = renderer.material.color;
                renderer.material.color = Color.green;
            }
        }

        private static void DrawInspector(GameObject obj)
        {
            GUILayout.Label("对象：" + obj.name);
            obj.SetActive(GUILayout.Toggle(obj.activeSelf, "启用"));
            Transform t = obj.transform;
            GUILayout.Label("位置");
            t.localPosition = Vector3Field(t.localPosition);
            GUILayout.Label("旋转");
            t.localEulerAngles = Vector3Field(t.localEulerAngles);
            GUILayout.Label("缩放");
            t.localScale = Vector3Field(t.localScale);
        }

        private static Vector3 Vector3Field(Vector3 value)
        {
            GUILayout.BeginHorizontal();
            value.x = FloatField(value.x); value.y = FloatField(value.y); value.z = FloatField(value.z);
            GUILayout.EndHorizontal();
            return value;
        }

        private static float FloatField(float value)
        {
            string text = GUILayout.TextField(value.ToString("0.###"), GUILayout.Width(65));
            float parsed;
            return float.TryParse(text, out parsed) ? parsed : value;
        }
    }
}
