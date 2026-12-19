import json, glob, os, sys

roots = [
    r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds",
    r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_harness_out",
    r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_harness_out2",
    r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports",
]

def scan(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        return None
    acts = data.get("actions")
    if not isinstance(acts, list):
        return None
    out = []
    for a in acts:
        if isinstance(a, dict) and a.get("eventType") == "Pause":
            out.append(a)
    return out

total = 0
for root in roots:
    if not os.path.isdir(root):
        continue
    for dirpath, _, files in os.walk(root):
        for fn in files:
            if not fn.endswith(".adofai"):
                continue
            p = os.path.join(dirpath, fn)
            res = scan(p)
            if res:
                total += len(res)
                print("=== %s  (%d Pause)" % (p, len(res)))
                for a in res:
                    print("   ", json.dumps(a, ensure_ascii=False))
print("TOTAL Pause events:", total)
