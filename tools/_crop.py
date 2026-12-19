# -*- coding: utf-8 -*-
"""裁切放大两张游戏截图，便于肉眼比对轨道/装饰的比例。"""
import os
try:
    from PIL import Image
except Exception as e:
    open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_crop_err.txt", "w", encoding="utf-8").write("no PIL: %r" % (e,))
    raise SystemExit(0)

T = r"C:\Users\miden\AppData\Local\Temp"
OUT = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools"

jobs = [
    ("2242_a", os.path.join(T, "ScreenShot_2026-09-24_224200_926.png"), (0, 300, 640, 560), 2),
    ("2242_b", os.path.join(T, "ScreenShot_2026-09-24_224200_926.png"), (0, 0, 1080, 340), 1),
    ("1948_a", os.path.join(T, "ScreenShot_2026-09-24_194853_127.png"), (0, 300, 640, 560), 2),
    ("1948_b", os.path.join(T, "ScreenShot_2026-09-24_194853_127.png"), (0, 0, 1080, 340), 1),
]
log = []
for name, src, box, scale in jobs:
    if not os.path.exists(src):
        log.append("%s: 源不存在 %s" % (name, src))
        continue
    im = Image.open(src).convert("RGB")
    log.append("%s: 原图 %s" % (name, im.size))
    c = im.crop(box)
    if scale != 1:
        c = c.resize((c.width * scale, c.height * scale), Image.LANCZOS)
    p = os.path.join(OUT, "_crop_%s.png" % name)
    c.save(p)
    log.append("   -> %s  %s" % (p, c.size))
open(os.path.join(OUT, "_crop.txt"), "w", encoding="utf-8").write("\n".join(log))
print("ok")
