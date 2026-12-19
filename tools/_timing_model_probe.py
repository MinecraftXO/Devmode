# -*- coding: utf-8 -*-
"""判定 ADOFAI「每格耗时」的模型，并算出换算是把整谱拉长/压短了多少。

两个候选模型（都用同一条 SetSpeed 时间轴）：
  H1 「1 格 = 1 拍」        : t = 60/bpm
  H2 「转角决定拍数」        : t = degree/180 * 60/bpm   (degree = 180 - Δ, 按 cw 方向取模)
                               与 scrMisc.GetTimeBetweenAngles 的形状一致

对同一张谱的两种算法都输出，再和该关卡文件夹里的音频实际时长对比 —— 哪个对得上，
游戏用的就是哪个模型；同时给出「换算产物 / 原谱」的总时长比，即换算把整谱拉伸了几倍。

只读，永不写盘。
"""
import glob
import json
import os
import struct

WORLDS = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds"
EXPORTS = r"D:\steam\steamapps\common\A Dance of Fire and Ice\Mods\devmode\exports"
OUT = r"C:\Users\miden\AppData\Local\Temp\timing_probe.txt"
MIDSPIN = 999.0


# ---------------- 音频时长 ----------------

def dur_wav(path):
    with open(path, "rb") as f:
        data = f.read()
    pos = 12
    fmt = None
    while pos + 8 <= len(data):
        cid = data[pos:pos + 4]
        size = struct.unpack_from("<I", data, pos + 4)[0]
        body = pos + 8
        if cid == b"fmt " and size >= 16:
            fmt = struct.unpack_from("<HHIIHH", data, body)
        elif cid == b"data":
            if fmt:
                channels, rate, byterate = fmt[1], fmt[2], fmt[3]
                return size / float(byterate), "wav"
            return None, "wav(data before fmt)"
        pos = body + size + (size & 1)
    return None, "wav(fail)"


def dur_ogg(path):
    with open(path, "rb") as f:
        data = f.read()
    rate = None
    idx = data.find(b"\x01vorbis")
    if idx >= 0 and idx + 16 < len(data):
        rate = struct.unpack_from("<I", data, idx + 12)[0]
    last_granule = None
    p = 0
    while True:
        p = data.find(b"OggS", p)
        if p < 0:
            break
        if p + 14 <= len(data):
            last_granule = struct.unpack_from("<q", data, p + 6)[0]
        p += 4
    if rate and last_granule:
        return last_granule / float(rate), "ogg"
    return None, "ogg(fail)"


def dur_mp3(path):
    """CBR 估算：找第一个有效帧头，按位率折算。"""
    with open(path, "rb") as f:
        data = f.read()
    rates = [None, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, None]
    i = 0
    while i + 4 < len(data):
        if data[i] == 0xFF and (data[i + 1] & 0xE0) == 0xE0:
            br = rates[(data[i + 2] >> 4) & 0x0F]
            srate_i = (data[i + 2] >> 2) & 0x03
            srates = [44100, 48000, 32000, None]
            if br and srate_i != 3:
                pad = (data[i + 2] >> 1) & 0x01
                frame = int(144 * br * 1000 / srates[srate_i]) + pad
                n = max(0, len(data) - i)
                return n * 8.0 / (br * 1000.0), "mp3(CBR est)"
        i += 1
    return None, "mp3(fail)"


def audio_durations(folder):
    out = []
    for p in sorted(glob.glob(os.path.join(folder, "*"))):
        ext = os.path.splitext(p)[1].lower()
        if ext not in (".wav", ".ogg", ".mp3", ".flac", ".m4a"):
            continue
        try:
            if ext == ".wav":
                d, how = dur_wav(p)
            elif ext == ".ogg":
                d, how = dur_ogg(p)
            elif ext == ".mp3":
                d, how = dur_mp3(p)
            else:
                d, how = None, ext + "(skip)"
        except Exception as e:
            d, how = None, "err:" + str(e)
        out.append((os.path.basename(p), os.path.getsize(p), d, how))
    return out


# ---------------- 谱面时间轴 ----------------

def load(path):
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def timeline(data):
    song = data.get("settings", {}) or {}
    bpm0 = float(song.get("bpm") or 120.0)
    angles = data.get("angleData") or []
    events = data.get("actions", []) or []

    speeds = {}
    twirls = set()
    pauses = {}
    for ev in events:
        t = str(ev.get("eventType") or "")
        fl = ev.get("floor")
        if fl is None:
            continue
        fl = int(fl)
        if t == "SetSpeed":
            st = str(ev.get("speedType") or "")
            if "mult" in st.lower():
                speeds[fl] = ("x", ev.get("bpmMultiplier", 1.0))
            else:
                speeds[fl] = ("bpm", ev.get("beatsPerMinute", bpm0))
        elif t == "Twirl":
            twirls.add(fl)
        elif t == "Pause":
            pauses[fl] = float(ev.get("duration") or 0.0)

    n = len(angles)
    bpm = bpm0
    cw = True
    h1 = 0.0
    h2 = 0.0
    hist = {}
    per_floor = []
    prev = None
    for i in range(n):
        if i in twirls:
            cw = not cw
        if i in speeds:
            kind, val = speeds[i]
            try:
                val = float(val)
            except (TypeError, ValueError):
                val = None
            if val:
                bpm = val if kind == "bpm" else bpm * val
        beat = 60.0 / bpm if bpm else 0.0
        extra = pauses.get(i, 0.0)
        t1 = beat * (1.0 + extra)
        h1 += t1

        # H2：先算该格相对上一格的转角 -> degree -> 拍数
        a = angles[i]
        if a != MIDSPIN and i > 0:
            if angles[i - 1] == MIDSPIN:
                base = prev
            else:
                base = prev + 180.0 if prev is not None else None
            if base is not None:
                d = (base - a) if cw else (a - base)
                d = d % 360.0
                if d == 0.0:
                    d = 360.0
                hist[round(d)] = hist.get(round(d), 0) + 1
                per_floor.append(t1)
                h2 += (d / 180.0) * beat + extra * beat
                prev = a
                continue
        if a != MIDSPIN:
            prev = a
        per_floor.append(t1)
        h2 += t1

    end_bpm = bpm
    return {
        "bpm0": bpm0, "floors": n, "end_bpm": end_bpm,
        "h1": h1, "h2": h2, "hist": hist,
        "speeds": speeds, "twirls": len(twirls), "pauses": pauses,
    }


def report(lines, label, path):
    if not os.path.exists(path):
        lines.append("  (缺) %s  %s" % (label, path))
        return None
    data = load(path)
    info = timeline(data)
    lines.append("  %s" % label)
    lines.append("      %s" % path)
    lines.append("      floors=%-5d bpm0=%-8s 末态bpm=%-9.3f SetSpeed=%d Twirl=%d Pause=%d"
                 % (info["floors"], info["bpm0"], info["end_bpm"], len(info["speeds"]),
                    info["twirls"], len(info["pauses"])))
    lines.append("      H1(1格=1拍)=%.3f s   H2(转角定拍)=%.3f s   H2/H1=%.4f"
                 % (info["h1"], info["h2"], (info["h2"] / info["h1"]) if info["h1"] else 0))
    top = sorted(info["hist"].items(), key=lambda kv: -kv[1])[:8]
    lines.append("      degree 直方图 top: " + ", ".join("%d°×%d" % kv for kv in top))
    for nm, size, d, how in audio_durations(os.path.dirname(path)):
        lines.append("      音频 %-40s %9d B  %s  %s"
                     % (nm, size, ("%.3f s" % d) if d else "-", how))
    return info


def main():
    lines = []
    lines.append("=== 未换算的原谱（2 球）===")
    origs = []
    for rel in ["CE\\main.adofai", "level\\main.adofai", "CE-TX\\main.adofai", "CE-TTX\\main.adofai"]:
        p = os.path.join(WORLDS, rel)
        if os.path.exists(p):
            origs.append((rel, p))
            report(lines, rel, p)

    lines.append("")
    lines.append("=== 换算产物 ===")
    convs = []
    for rel in ["CE-X_三球\\main.adofai", "CI-X_三球\\main.adofai", "CI-X_三球\\backup.adofai",
                "XS-X_三球\\main.adofai", "CETX-X_三球\\main.adofai",
                "CE-TX Dramatic Entrance!_三球\\main.adofai",
                "CE-X_三球\\backup.adofai"]:
        p = os.path.join(WORLDS, rel)
        if os.path.exists(p):
            convs.append((rel, p))
            report(lines, rel, p)

    lines.append("")
    lines.append("=== exports 成对（同一次换算的源谱 + 产物）===")
    pairs = []
    for p in sorted(glob.glob(os.path.join(EXPORTS, "planets_original_*.adofai"))):
        ts = os.path.basename(p)[len("planets_original_"):-len(".adofai")]
        q = os.path.join(EXPORTS, "planets_from2to3_" + ts + ".adofai")
        if os.path.exists(q):
            pairs.append((ts, p, q))
    for ts, a, b in pairs[-4:]:
        ia = report(lines, "original_" + ts, a)
        ib = report(lines, "from2to3_" + ts, b)
        if ia and ib:
            lines.append("      >>> 产物/原谱  H1 比 = %.4f   H2 比 = %.4f   (原谱 bpm %s -> 产物 %s)"
                         % (ib["h1"] / ia["h1"], ib["h2"] / ia["h2"], ia["bpm0"], ib["bpm0"]))

    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("wrote", OUT, len(lines))


if __name__ == "__main__":
    main()
