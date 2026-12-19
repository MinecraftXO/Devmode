"""Post-deploy step for the devmode mod: drop UnityModManager dll caches and byte-verify.

UMM caches the patched assembly as `devmode.dll.<n>.cache` next to the dll. If a stale
cache is left behind, UMM silently loads the OLD assembly and "the change did nothing".
deploy.ps1 tries to remove it, but its safe-delete wrapper can fail; this script is the
deterministic follow-up.

Then it byte-searches the deployed dll for markers of the change (CN strings live in the
#US heap as UTF-16LE, class/member names in #Strings as UTF-8 -- searching raw byte
subsequences avoids the odd/even offset pitfall of decoding the whole file).

Usage:
  python tools/verify_deploy.py [modDir] [--needles <file>]
"""

import os
import sys
import time

DEFAULT_MOD_DIR = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode"

# (label, encoding, needle) -- encoding: 'u16' for #US metadata strings, 'u8' for names.
NEEDLES = [
    ("CN 关卡目录=", "u16", "关卡目录="),
    ("CN 音乐名含路径非法字符", "u16", "音乐名含路径非法字符"),
    ("CN 缺：", "u16", "缺："),
    ("member HasInvalidPathChars", "u8", "HasInvalidPathChars"),
    ("member AssetLookupNote", "u8", "AssetLookupNote"),
    ("member BuildInvalidPathChars", "u8", "BuildInvalidPathChars"),
    ("member MissingNames", "u8", "MissingNames"),
]


def remove_caches(mod_dir, lines):
    lines.append("=== devmode.dll* before ===")
    for name in sorted(os.listdir(mod_dir)):
        if name.startswith("devmode.dll"):
            path = os.path.join(mod_dir, name)
            lines.append("  %-42s %10d  %s" % (name, os.path.getsize(path), time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(path)))))

    caches = [n for n in os.listdir(mod_dir) if n.startswith("devmode.dll.") and n.endswith(".cache")]
    lines.append("=== removing %d cache file(s) ===" % len(caches))
    for name in caches:
        path = os.path.join(mod_dir, name)
        try:
            os.remove(path)
            lines.append("  removed " + name)
        except Exception as exc:  # noqa: BLE001
            lines.append("  FAILED %s : %s" % (name, exc))

    left = [n for n in os.listdir(mod_dir) if n.startswith("devmode.dll.") and n.endswith(".cache")]
    lines.append("  caches left: %s" % (left if left else "none"))
    return left


def main():
    args = sys.argv[1:]
    mod_dir = DEFAULT_MOD_DIR
    if args and not args[0].startswith("--"):
        mod_dir = args[0]
        args = args[1:]
    needles = NEEDLES
    if "--needles" in args:
        with open(args[args.index("--needles") + 1], encoding="utf-8") as handle:
            needles = [tuple(line.rstrip("\n").split("\t", 2)) for line in handle if line.strip()]

    lines = []
    if not os.path.isdir(mod_dir):
        lines.append("mod dir missing: %s" % mod_dir)
        print("\n".join(lines))
        return 1
    remove_caches(mod_dir, lines)

    dll = os.path.join(mod_dir, "devmode.dll")
    with open(dll, "rb") as handle:
        raw = handle.read()
    lines.append("=== verify %s (%d bytes, %s) ===" % (dll, len(raw), time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(dll)))))
    for label, enc, needle in needles:
        blob = needle.encode("utf-16-le") if enc == "u16" else needle.encode("utf-8")
        lines.append("  %-34s %s" % (label, "FOUND" if blob in raw else "missing"))

    text = "\n".join(lines)
    print(text)
    with open(os.path.join(os.environ.get("TEMP", "."), "deployverify.txt"), "w", encoding="utf-8") as handle:
        handle.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
