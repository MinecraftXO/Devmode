# -*- coding: utf-8 -*-
"""Extract UTF-16LE strings from the game assembly and filter by keywords."""
import re
import sys

DLL = r"D:\steam\steamapps\common\A Dance of Fire and Ice\A Dance of Fire and Ice_Data\Managed\Assembly-CSharp.dll"
raw = open(DLL, "rb").read()

# naive UTF-16LE printable run extraction
strings = []
i = 0
n = len(raw)
buf = []
while i + 1 < n:
    ch = raw[i] | (raw[i + 1] << 8)
    if 32 <= ch < 127 or 0x4E00 <= ch <= 0x9FFF:
        buf.append(chr(ch))
        i += 2
    else:
        if len(buf) >= 4:
            strings.append("".join(buf))
        buf = []
        i += 2
if len(buf) >= 4:
    strings.append("".join(buf))

pat = re.compile(sys.argv[1] if len(sys.argv) > 1 else "Twirl|Rotat|rotat")
seen = set()
for s in strings:
    if pat.search(s) and s not in seen:
        seen.add(s)
        print(repr(s))
print("total strings:", len(strings), "matches:", len(seen))
