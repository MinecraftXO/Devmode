# -*- coding: utf-8 -*-
"""bmp2png.py —— 纯 Python 把 24/32 位 BMP 转成 PNG（手写 PNG 编码，用 zlib）。
用法: python bmp2png.py in.bmp out.png
"""
import struct, sys, zlib


def load_bmp(path):
    with open(path, "rb") as f:
        data = f.read()
    assert data[:2] == b"BM", "not a BMP"
    data_off = struct.unpack_from("<I", data, 10)[0]
    hdr_size = struct.unpack_from("<I", data, 14)[0]
    w, h = struct.unpack_from("<ii", data, 18)
    bpp = struct.unpack_from("<H", data, 28)[0]
    compression = struct.unpack_from("<I", data, 30)[0]
    assert compression == 0, "compressed BMP unsupported: %d" % compression
    assert bpp in (24, 32), "bpp %d unsupported" % bpp
    bottom_up = h > 0
    H = abs(h)
    Bpp = bpp // 8
    stride = ((w * bpp + 31) // 32) * 4
    rows = []
    for y in range(H):
        src_y = (H - 1 - y) if bottom_up else y
        base = data_off + src_y * stride
        row = bytearray(w * 4)
        for x in range(w):
            o = base + x * Bpp
            b, g, r = data[o], data[o + 1], data[o + 2]
            a = data[o + 3] if Bpp == 4 else 255
            row[x * 4:x * 4 + 4] = bytes((r, g, b, a))
        rows.append(bytes(row))
    return w, H, rows


def write_png(path, w, h, rows):
    raw = b"".join(b"\x00" + r for r in rows)

    def chunk(tag, payload):
        c = tag + payload
        return struct.pack(">I", len(payload)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]
    w, h, rows = load_bmp(src)
    write_png(dst, w, h, rows)
    print("OK %dx%d -> %s" % (w, h, dst))
