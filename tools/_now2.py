import os, time
L=[]
def add(s=""): L.append(str(s))
roots = [
 r"C:\Users\miden\AppData\LocalLow\fizzd",
 r"C:\Users\miden\AppData\LocalLow",
 r"C:\Users\miden\AppData\LocalLow\7th Beat Games",
]
for r in roots:
    add("### %s exists=%s" % (r, os.path.isdir(r)))
    if os.path.isdir(r):
        for dp, dn, fn in os.walk(r):
            for f in fn:
                if f.lower().endswith(".log"):
                    p=os.path.join(dp,f)
                    add("   %s  %d  %s" % (p, os.path.getsize(p), time.strftime("%m-%d %H:%M:%S", time.localtime(os.path.getmtime(p)))))
add("")
add("=== Worlds\\CETX-X_三球 listing ===")
p = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CETX-X_三球"
for f in sorted(os.listdir(p)):
    fp=os.path.join(p,f)
    add("  %-30s %8d  %s" % (f, os.path.getsize(fp), time.strftime("%m-%d %H:%M:%S", time.localtime(os.path.getmtime(fp)))))
add("")
add("=== Worlds\\CI-X_三球 listing ===")
p = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CI-X_三球"
for f in sorted(os.listdir(p)):
    fp=os.path.join(p,f)
    add("  %-30s %8d  %s" % (f, os.path.getsize(fp), time.strftime("%m-%d %H:%M:%S", time.localtime(os.path.getmtime(fp)))))
open(r"C:\Users\miden\Documents\ChatGPT\冰与火devmod\tools\_now2.txt","w",encoding="utf-8").write("\n".join(L))
print("ok")
