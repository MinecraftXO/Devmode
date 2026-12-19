# -*- coding: utf-8 -*-
"""验证「网格吸附」：把参考实现的 _computeAngle 加一步吸附，看输出转角是否都落在
目标球数的网格上（步长 = 90 / to），并统计改动量。对源谱本来就是 90° 倍数的关卡应零改动。"""
import importlib.util
import json
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(os.path.dirname(HERE), ".workbuddy", "ref", "refcore.py")


def load_ref():
    spec = importlib.util.spec_from_file_location("refcore", REF)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ref = load_ref()


class SnapLevel(ref.Level):
    """与参考实现逐行一致，只在 degree 缩放之后插一步「吸附到 90/to 网格」。"""
    snap_count = 0

    def _computeAngle(self, angle, clockwise, index, old_angle, old_planets):
        midspin = self.main['angleData'][index - 1] == 999
        old_angle += not midspin and 180
        degree = round(old_angle - angle if clockwise else angle - old_angle, 2) % 360 or 360

        if self.planets[index]['from'] != self.planets[index]['to']:
            from_degree = (self.planets[index]['from'] - 2) * 180 / self.planets[index]['from']
            to_degree = (self.planets[index]['to'] - 2) * 180 / self.planets[index]['to']
            rate = self.planets[index]['from'] / self.planets[index]['to']
            degree = degree * rate if midspin else (degree - from_degree) * rate + to_degree

            to = self.planets[index]['to']
            lattice = 90.0 / to
            snapped = round(degree / lattice) * lattice
            if abs(snapped - degree) > 1e-6:
                degree = snapped % 360
                self.snap_count += 1

            if index in self.holds:
                hold_degree = degree + (self.holds[index]['degree'] + (degree <= from_degree and 360)) * rate
                degree = hold_degree % 360
                self.main['actions'][self.holds[index]['index']]['duration'] = (hold_degree - (degree <= to_degree and 360)) // 360

        if self.planets[index]['to'] != old_planets:
            rate = (self.planets[index - 2]['to'] if midspin else self.planets[index - 1]['to']) / self.planets[index]['to']
            if not index in self.accelerates:
                self.main['actions'].append({'beatsPerMinute': 100, 'bpmMultiplier': rate,
                                             "eventType": "SetSpeed", 'floor': index, 'speedType': 'Multiplier'})
            elif self.accelerates[index]['speedType'] == 'Multiplier':
                self.main['actions'][self.accelerates[index]['index']]['bpmMultiplier'] *= rate
            self.main['actions'].append({"eventType": "MultiPlanet", "floor": index, "planets": self.planets[index]['to']})

        last_angle = self.main['angleData'][index - 2] if midspin else self.main['angleData'][index - 1] + 180
        self.main['angleData'][index] = round(last_angle - degree if clockwise else degree + last_angle, 2) % 360
        return self


def turns(angles, to):
    out = []
    on = 0
    off = 0
    offs = Counter()
    for i in range(1, len(angles)):
        if angles[i] == 999 or angles[i - 1] == 999:
            continue
        d = (angles[i] - angles[i - 1]) % 360
        if d > 180:
            d -= 360
        out.append(d)
    lattice = 90.0 / to
    for d in out:
        if abs(d / lattice - round(d / lattice)) < 1e-6:
            on += 1
        else:
            off += 1
            offs[round(d, 2)] += 1
    return on, off, offs


def run(path, to):
    with open(path, "r", encoding="utf-8-sig") as fh:
        base = json.load(fh)
    lv0 = ref.Level(json.loads(json.dumps(base)))
    lv0.loadLevelFromMain()
    lv0.setPlanets(1, lv0.length, to)
    lv0.convertByPlanets()
    on0, off0, offs0 = turns([float(x) for x in lv0.main['angleData']], to)

    lv1 = SnapLevel(json.loads(json.dumps(base)))
    lv1.loadLevelFromMain()
    lv1.setPlanets(1, lv1.length, to)
    lv1.convertByPlanets()
    on1, off1, offs1 = turns([float(x) for x in lv1.main['angleData']], to)

    print("  %s  (→ %d 球，网格步长 %.1f°)" % (os.path.basename(path), to, 90.0 / to))
    print("    参考实现原样 ：网格内 %d / 网格外 %d %s" % (on0, off0, ("— 网格外转角：" + str(dict(offs0))) if off0 else ""))
    print("    加网格吸附后 ：网格内 %d / 网格外 %d %s" % (on1, off1, ("— 网格外转角：" + str(dict(offs1))) if off1 else ""))
    print("    吸附改动格数 = %d" % lv1.snap_count)


if __name__ == "__main__":
    print("=" * 72)
    run(sys.argv[1], int(sys.argv[3]) if len(sys.argv) > 3 else 3)
    if len(sys.argv) > 2:
        run(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 3)
