# -*- coding: utf-8 -*-
"""Find Chinese/English terms in ADOFAI's assembly + list StreamingAssets."""
import os

GAME = r"D:\steam\steamapps\common\A Dance of Fire and Ice"
DLL = os.path.join(GAME, "A Dance of Fire and Ice_Data", "Managed", "Assembly-CSharp.dll")
SA = os.path.join(GAME, "A Dance of Fire and Ice_Data", "StreamingAssets")

print("== StreamingAssets ==")
for dp, dn, fn in os.walk(SA):
    for f in fn:
        p = os.path.join(dp, f)
        print("  ", os.path.getsize(p), p)

raw = open(DLL, "rb").read()
print("== DLL size:", len(raw))

needles = ["旋转", "红", "Twirl", "SetPlanetRotation", "MultiPlanet", "planetEase",
           "lockRot", "rotation", "Rotate", "twirl"]
for n in needles:
    for enc, tag in (("utf-16-le", "u16"), ("utf-8", "u8")):
        nb = n.encode(enc)
        idxs = []
        start = 0
        while True:
            i = raw.find(nb, start)
            if i < 0:
                break
            idxs.append(i)
            start = i + 1
        if idxs:
            print("%-18s %s : %d" % (n, tag, len(idxs)))
            for i in idxs[:6]:
                ctx = raw[max(0, i - 50):i + 50].decode(enc, "ignore")
                print("     |", ctx.replace("\n", " ").replace("\x00", " "))
