# -*- coding: utf-8 -*-
"""从 resources.assets 提取官方内置谱面（RJ-X / XO-X 等内部关卡，明文 JSON TextAsset）。

坑位记录（2026-09-27 实测）：
- 官方序列化 JSON 里有「双逗号」`false, ,` 与尾逗号 → 先清理再 json 解析；
- angleData 不一定在文档开头（settings 在前）→ '{' 距命中点可能超过 8 字节；
- TextAsset 布局通常 = 名字\\0 + 数据长度u32 + JSON（长度字段前偶有对齐填充），
  名字提取失败时退回用 settings.song 命名。
"""
import json, re, os, struct

ASSETS = r"D:\steam\steamapps\common\A Dance of Fire and Ice\A Dance of Fire and Ice_Data\resources.assets"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_extract", "internal")
DEC = json.JSONDecoder(strict=False)


def clean_json(txt):
    txt = txt.replace(", ,", ",")
    txt = re.sub(r",\s*([}\]])", r"\1", txt)
    # 官方序列化还会漏掉 ]/} 与下一个键之间的逗号
    txt = re.sub(r"([}\]])\s*\n(\s*)([\"\]\}])", r"\1,\n\2\3", txt)
    return txt


def parse_at(data, brace, need_end, cap=24_000_000):
    """从 brace 起 raw_decode，渐进扩片。成功且 need_end 落在区间内 → (obj, end)。"""
    n = 1 << 16
    while n <= cap:
        txt = data[brace:brace + n].decode("utf-8", "replace")
        for t in (txt, clean_json(txt)):
            try:
                obj, end = DEC.raw_decode(t)
            except Exception:
                continue
            if isinstance(obj, dict) and "angleData" in obj and end >= need_end:
                return obj, end
        n *= 4
    return None


def name_before(data, brace):
    """TextAsset 名字 = 数据长度字段前的 C 字符串（对 shift 重试）。"""
    for shift in range(4, 9):
        p = brace - shift
        if p < 260:
            break
        j = p
        while j > p - 256 and data[j - 1] not in (0,) and 0x20 <= data[j - 1] <= 0x7E:
            j -= 1
        name = data[j:p].decode("ascii", "replace")
        if re.fullmatch(r"[\w .()-]{2,40}", name or ""):
            return name
    return ""


def main():
    os.makedirs(OUT, exist_ok=True)
    data = open(ASSETS, "rb").read()
    size = len(data)
    pos, docs, fails = 0, {}, 0
    while True:
        k = data.find(b'"angleData"', pos)
        if k == -1:
            break
        pos = k + 1
        found = None
        # 候选 '{'：从最近往前最多 40 个（2MB 窗口）
        p = k
        for _ in range(40):
            p = data.rfind(b"{", max(0, k - 2_000_000), p)
            if p == -1:
                break
            r = parse_at(data, p, k - p)
            if r is not None:
                found = (r[0], p)
                break
        if found is None:
            fails += 1
            print("FAIL @%d" % k)
            continue
        obj, brace = found
        name = name_before(data, brace)
        st = obj.get("settings") or {}
        song = str(st.get("song") or "(no title)")
        artist = str(st.get("artist") or "")
        tiles = len(obj.get("angleData", []))
        key = (name, song, tiles)
        if key not in docs:
            docs[key] = obj
            print("OK  asset=%-12r 歌=%-44r 格%5d 事件%5d BPM %-6s %r"
                  % (name[:12], song[:44], tiles, len(obj.get("actions", [])), st.get("bpm"), artist[:20]))
    print("\n成功 %d 个文档，失败 %d" % (len(docs), fails))
    for (name, song, tiles), obj in sorted(docs.items(), key=lambda kv: (kv[0][1], kv[0][2])):
        safe = re.sub(r"[^\w.-]+", "_", (name + "-" if name else "") + song)[:56] or "untitled"
        fn = os.path.join(OUT, "%s__%d.adofai" % (safe, tiles))
        with open(fn, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=1)
    print("落盘 → %s" % OUT)


if __name__ == "__main__":
    main()
