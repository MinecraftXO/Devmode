# -*- coding: utf-8 -*-
"""提取官方全部内置谱面（resources.assets 里的 TextAsset，明文 JSON）。

不依赖长度字段：对每个 "angleData" 命中，向前扫 '{' 候选，逐个 raw_decode，
成功即为准 —— 彻底避开对齐填充导致的截断。
"""
import json, re, os, struct

ASSETS = r"D:\steam\steamapps\common\A Dance of Fire and Ice\A Dance of Fire and Ice_Data\resources.assets"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_extract", "internal")
DEC = json.JSONDecoder(strict=False)

def main():
    os.makedirs(OUT, exist_ok=True)
    data = open(ASSETS, "rb").read()
    pos, got, fails = 0, [], 0
    while True:
        k = data.find(b'"angleData"', pos)
        if k == -1:
            break
        pos = k + 1
        obj = None
        # 从 k 往前找 '{' 候选（最近的优先，最多 64 个 / 8KB 窗口）
        cands = []
        p = k
        for _ in range(64):
            p = data.rfind(b"{", max(0, p - 2048), p)
            if p == -1:
                break
            cands.append(p)
        for p in cands:
            txt = re.sub(r",\s*([}\]])", r"\1",
                         data[p:p + 8_000_000].decode("utf-8", "replace"))
            try:
                obj, _ = DEC.raw_decode(txt)
                break
            except Exception:
                continue
        if obj is None or not isinstance(obj, dict):
            fails += 1
            print("FAIL @%d" % k)
            continue
        st = obj.get("settings") or {}
        got.append((str(st.get("song") or "(no title)"), str(st.get("artist") or ""),
                    st.get("bpm"), len(obj.get("angleData", [])),
                    len(obj.get("actions", [])), len(obj.get("decorations", [])), obj))
    print("解析成功 %d / 命中 %d   失败 %d" % (len(got), len(got) + fails, fails))

    # 去重落盘：歌名_格数
    seen = {}
    for song, artist, bpm, tiles, acts, decos, obj in got:
        key = "%s__%d" % (re.sub(r"[^\w.-]+", "_", song)[:48], tiles)
        if key in seen:
            continue
        seen[key] = obj
        json.dump(obj, open(os.path.join(OUT, key + ".adofai"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
    print("落盘 %d 个 → %s" % (len(seen), OUT))
    print("\n== 清单（按歌名） ==")
    for song, artist, bpm, tiles, acts, decos, _ in sorted(got, key=lambda v: v[0].lower()):
        print("  %-48r 格%5d 事件%5d 装饰%4d BPM %-9s %r" % (
            song[:48], tiles, acts, decos, bpm, artist[:24]))

if __name__ == "__main__":
    main()
