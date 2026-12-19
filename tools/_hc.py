import hashlib, zipfile, os
dll = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\devmode.dll"
zip = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\dist\devmode-2.49.5-fix-snap-degenerate-and-scene-export.zip"
lines = []
def sha(p):
    h = hashlib.sha256()
    with open(p,'rb') as f:
        for c in iter(lambda: f.read(1<<20), b''): h.update(c)
    return h.hexdigest().upper()
lines.append("dll_size=%d" % os.path.getsize(dll))
lines.append("dll_sha256=%s" % sha(dll))
lines.append("zip_size=%d" % os.path.getsize(zip))
lines.append("zip_sha256=%s" % sha(zip))
with zipfile.ZipFile(zip) as z:
    for i in z.infolist():
        lines.append("  %s  %d" % (i.filename, i.file_size))
open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_state_check2.txt","w",encoding="utf-8").write("\n".join(lines))
print("ok")
