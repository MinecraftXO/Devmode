# -*- coding: utf-8 -*-
"""Byte-level verification of the deployed v2.49.5 devmode.dll.

Heap rules (learned the hard way on this project):
  - string literals  -> #US heap      -> UTF-16LE
  - type/method/field names -> #Strings -> UTF-8
"""
import os, re, hashlib, zipfile

MOD = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\devmode.dll"
DIST = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\dist\devmode\devmode.dll"
ZIPDIR = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\dist"
OUT = r"C:\Users\miden\AppData\Local\Temp\verify2495.txt"

UTF8_NEEDLES = [
    "TryReadFloorSpeed", "AvoidedTurnarounds", "turnaroundAvoided",
    "AppendDetectedChanges", "snapToLattice",
]
UTF16_NEEDLES = [
    "（其中 ",
    " 处避开退化角，没有被当成 2 拍掉头）",
    "measuredFloors=",
    "skippedFloors=",
    "未读到任何格速度（缺 scrFloor.speed 字段与 ffxSpeed 组件）。已写入组件报告。",
    ",\"positionOffset\":[",
    ",\"scale\":[",
    ",\"visible\":",
]
GONE_UTF16 = [":SetSpeed:"]      # old cumulative-as-relative key building, must be gone


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest().upper()


def main():
    L = []
    data = open(MOD, "rb").read()
    L.append("dll size = %d" % len(data))
    L.append("dll sha256 = %s" % sha(MOD))
    L.append("dist  sha256 = %s   %s" % (sha(DIST), "SAME" if sha(DIST) == sha(MOD) else "**DIFFERENT**"))

    hits = misses = 0
    L.append("")
    L.append("-- UTF-8 (#Strings: type / member names) --")
    for n in UTF8_NEEDLES:
        ok = n.encode("utf-8") in data
        hits += ok
        misses += (not ok)
        L.append("  %-24s %s" % (n, "FOUND" if ok else "**MISSING**"))
    L.append("")
    L.append("-- UTF-16 (#US: string literals) --")
    for n in UTF16_NEEDLES:
        ok = n.encode("utf-16-le") in data
        hits += ok
        misses += (not ok)
        L.append("  %-58s %s" % (n[:56], "FOUND" if ok else "**MISSING**"))
    L.append("")
    L.append("-- negative (must be absent) --")
    for n in GONE_UTF16:
        gone = n.encode("utf-16-le") not in data
        hits += gone
        misses += (not gone)
        L.append("  %-58s %s" % (n, "GONE (OK)" if gone else "**STILL PRESENT**"))

    L.append("")
    L.append("-- package --")
    zips = [f for f in os.listdir(ZIPDIR) if f.startswith("devmode-2.49.5") and f.endswith(".zip")]
    for z in zips:
        p = os.path.join(ZIPDIR, z)
        L.append("  %s (%d B)" % (z, os.path.getsize(p)))
        try:
            with zipfile.ZipFile(p) as zf:
                names = zf.namelist()
                L.append("    entries: " + ", ".join(names))
                inner = zf.read("devmode.dll")
                same = hashlib.sha256(inner).hexdigest().upper() == sha(MOD)
                L.append("    dll inside zip == deployed dll : %s" % ("YES" if same else "**NO**"))
                info = zf.read("Info.json").decode("utf-8-sig")
                m = re.search(r'"Version"\s*:\s*"([^"]+)"', info)
                L.append("    Info.json version = %s" % (m.group(1) if m else "?"))
        except Exception as e:
            L.append("    ERR " + str(e))

    L.append("")
    L.append("RESULT: %d FOUND/GONE, %d MISSING/BAD" % (hits, misses))
    open(OUT, "w", encoding="utf-8").write("\n".join(L))
    print("ok")


if __name__ == "__main__":
    main()
