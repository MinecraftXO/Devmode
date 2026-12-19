# -*- coding: utf-8 -*-
# 目视验证：把换算件开头 N 格按「原位」与「Assemble ±4 预散开」两种状态画出来，
# 与用户截图比对，判断「刚开始很乱」是不是聚拢预散开造成的。
# 纯 Python 手写 PNG（本机无 PIL / 无网络）。
import json, io, math, zlib, struct, random, os

ROOT = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"
CONV = r"C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\3656028222_三球\main.adofai"
ORIG = r"D:\steam\steamapps\workshop\content\977950\3656028222\main.adofai"
OUT = os.path.join(ROOT, "tools", "_ng_render.png")

W = H = 760
BG = (24, 26, 32)
GREY = (120, 126, 140)
RED = (225, 78, 78)
BLUE = (86, 156, 240)


def load(p):
    return json.load(io.open(p, encoding='utf-8-sig'))


def walk(ang):
    x = y = 0.0
    d = 0.0
    pos = [(0.0, 0.0)]
    dirs = [0.0]
    for a in ang[:-1]:
        if isinstance(a, str):
            a = {"E": 0, "R": 15}.get(a.strip(), 0)
        d += float(a)
        r = math.radians(d)
        x += math.sin(r)
        y += math.cos(r)
        pos.append((x, y))
        dirs.append(d)
    return pos, dirs


class Canvas(object):
    def __init__(self, w, h, bg):
        self.w, self.h = w, h
        self.buf = bytearray(bg * (w * h))

    def px(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.buf[i:i + 3] = bytes(c)

    def poly(self, pts, c):
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        x0, x1 = int(min(xs)), int(max(xs)) + 1
        y0, y1 = int(min(ys)), int(max(ys)) + 1
        n = len(pts)
        for yy in range(max(0, y0), min(self.h, y1)):
            for xx in range(max(0, x0), min(self.w, x1)):
                npos = nneg = 0
                for k in range(n):
                    ax, ay = pts[k]
                    bx, by = pts[(k + 1) % n]
                    cr = (bx - ax) * (yy + 0.5 - ay) - (by - ay) * (xx + 0.5 - ax)
                    if cr > 0:
                        npos += 1
                    elif cr < 0:
                        nneg += 1
                if npos == 0 or nneg == 0:
                    self.px(xx, yy, c)

    def line(self, p, q, c):
        n = int(max(abs(q[0] - p[0]), abs(q[1] - p[1]))) + 1
        for i in range(n + 1):
            t = i / float(n)
            self.px(int(p[0] + (q[0] - p[0]) * t), int(p[1] + (q[1] - p[1]) * t), c)

    def save(self, path):
        raw = b''.join(b'\x00' + bytes(self.buf[y * self.w * 3:(y + 1) * self.w * 3]) for y in range(self.h))

        def chunk(t, d):
            return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
        hdr = struct.pack('>IIBBBBB', self.w, self.h, 8, 2, 0, 0, 0)
        io.open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', hdr) + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))


N = 45
SIDE = 0.86


def draw(cv, pos, dirs, cx, cy, scale, seed, scatter):
    rnd = random.Random(seed)
    for i in range(min(N, len(pos))):
        px, py = pos[i]
        rot = dirs[i]
        if scatter:
            px += rnd.uniform(-4.0, 4.0)
            py += rnd.uniform(-4.0, 4.0)
            rot += rnd.uniform(-75.0, 75.0)
        sx = cx + (px) * scale
        sy = cy - (py) * scale
        a = math.radians(rot)
        ca, sa = math.cos(a), math.sin(a)
        hs = SIDE * 0.5 * scale
        pts = []
        for ux, uy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            lx, ly = ux * hs, uy * hs
            pts.append((sx + lx * ca - ly * sa, sy - (lx * sa + ly * ca)))
        if i < 15:
            col = RED
        elif i < 69:
            col = BLUE
        else:
            col = GREY
        cv.poly(pts, col)


def main():
    d = load(CONV)
    o = load(ORIG)
    ang = d["angleData"]
    pos, dirs = walk(ang)
    opos, odirs = walk(o["angleData"])

    # 两栏：左 = 原位（换算件），右 = ±4 预散开
    cv = Canvas(W * 2, H, BG)
    def center(cv, pos, x0, x1):
        xs = [p[0] for p in pos[:N]]
        ys = [p[1] for p in pos[:N]]
        mx = (min(xs) + max(xs)) / 2.0
        my = (min(ys) + max(ys)) / 2.0
        return (x0 + x1) / 2.0 - mx * 0, (min(ys) + max(ys)) / 2.0
    xs = [p[0] for p in pos[:N]]
    ys = [p[1] for p in pos[:N]]
    # 视野按「散开后的并集包围盒」定，两栏共用，保证散开看得见
    rnd = random.Random(7)
    sxs = [pos[i][0] + rnd.uniform(-4, 4) for i in range(min(N, len(pos)))]
    sys_ = [pos[i][1] + rnd.uniform(-4, 4) for i in range(min(N, len(pos)))]
    ax = min(xs + sxs); bx = max(xs + sxs)
    ay = min(ys + sys_); by = max(ys + sys_)
    mx = (ax + bx) / 2.0
    my = (ay + by) / 2.0
    span = max(bx - ax, by - ay) + 4.0
    scale = min(W, H) / span

    draw(cv, [(p[0] - mx, p[1] - my) for p in pos], dirs, W * 0.5, H * 0.5, scale, 7, False)
    draw(cv, [(p[0] - mx, p[1] - my) for p in pos], dirs, W * 1.5, H * 0.5, scale, 7, True)

    # 左栏底部标注：原位（红=0..14 蓝=15..68 灰=其余）
    cv.save(OUT)
    print("saved", OUT, os.path.getsize(OUT), "bytes")
    print("scale=%.2f  span=%.1f" % (scale, span))
    print("换算件前 220 格包围盒: x[%.2f,%.2f] y[%.2f,%.2f]" % (min(xs), max(xs), min(ys), max(ys)))
    oxs = [p[0] for p in opos[:N]]
    oys = [p[1] for p in opos[:N]]
    print("原谱  前 220 格包围盒: x[%.2f,%.2f] y[%.2f,%.2f]" % (min(oxs), max(oxs), min(oys), max(oys)))


main()
