# -*- coding: utf-8 -*-
"""v2.50.74 补丁：聚合（聚拢）门控从「段级」收紧到「格级」。

用户报「怎么没有淡入了」——实测换算件里 v2.50.73 的段级判定退化成「几乎全谱聚合」
（CI-X 11/11 段聚合 / 覆盖 88%、oyasmy 7/7 段 / 84%，淡入只剩 2~12%）。
本次把 0/1/2 三档改成**逐格**判定：密格且真重合=聚合，密格但不重合=淡入，非密格=其它段。
"""
import io
import os
import sys

ROOT = r"C:\Users\miden\Documents\ChatGPT\冰与火devmod"


def patch(path, pairs):
    raw = io.open(path, "rb").read().decode("utf-8")
    for i, (old, new) in enumerate(pairs):
        cnt = raw.count(old)
        if cnt != 1:
            print("!! %s 片段 %d 命中 %d 次（应为 1）" % (os.path.basename(path), i + 1, cnt))
            sys.exit(1)
        raw = raw.replace(old, new)
    io.open(path, "wb").write(raw.encode("utf-8"))
    print("OK %s（%d 处）" % (os.path.basename(path), len(pairs)))


# ---------------- src/TrackDensityAnimator.cs ----------------
A_OLD = """            int denseSegments = 0;
            // v2.50.73：其中真正用聚合（聚拢）出现的段数（= 含真重合的密格段）。
            int assembleSegments = 0;
"""
A_NEW = """            int denseSegments = 0;
            // v2.50.74：其中真正用聚合（聚拢）出现的段数（= 真重合的格）。
            int assembleSegments = 0;
            // v2.50.74：密格但不重合、出现改走 Fade 淡入的段数。
            int denseFadeSegments = 0;
"""

B_OLD = """            int segS = -1;
            float segPeak = 0f;
            bool segDense = false;
            // v2.50.73：本段是否含真重合 —— 决定出现动画用聚合（聚拢）还是淡入。
            bool segOverlap = false;
            for (int i = 0; i <= n; i++)
            {
                bool inSeg = i < n && !excluded[i];
                bool tierSwitch = inSeg && segS >= 0 && denseTile[i] != segDense;
"""
B_NEW = """            int segS = -1;
            float segPeak = 0f;
            // v2.50.74：出现动画改成**格级**门控（用户口径「有淡出的话就不必要聚拢了，如果重叠才
            // 聚拢」）—— 0 = 密格且真重合（聚合/聚拢），1 = 密格但不重合（淡入，淡出仍按密度自适应），
            // 2 = 非密格（其它段）。v2.50.73 用的**段级**判定（段内含任一重合格就整段聚合）在换算件上
            // 退化成「几乎全谱聚合」：CI-X 实测 11/11 段聚合（覆盖 88%）、oyasmy 7/7 段（84%），
            // 淡入只剩 2~12% ⇒ 用户报「怎么没有淡入了」。逐格判定后只有真正重叠的格聚拢。
            int segTier = 2;
            int TierAt(int idx)
            {
                if (!denseTile[idx])
                {
                    return 2;
                }

                return options.AssembleOnlyWhenOverlap && !overlapTile[idx] ? 1 : 0;
            }

            for (int i = 0; i <= n; i++)
            {
                bool inSeg = i < n && !excluded[i];
                bool tierSwitch = inSeg && segS >= 0 && TierAt(i) != segTier;
"""

C_OLD = """                    if (segDense)
                    {
                        denseSegments++;
                        behind = BeatsForDensity(segPeak, options);
                        behindUsedMin = Math.Min(behindUsedMin, behind);
                        behindUsedMax = Math.Max(behindUsedMax, behind);
                        segDisappear = "Fade";
                        // v2.50.73：聚合（聚拢）只在**真重合**的段用 —— 用户口径「有淡出的话就不必要
                        // 聚拢了，如果重叠才聚拢」。纯角度密度、几何上并不重叠的密格段改走 Fade 淡入
                        //（与其它段一致），淡出仍按密度自适应（上面的 behind）。关掉 AssembleOnlyWhenOverlap
                        // 即退回 v2.50.72 的「凡判密段都聚合」。
                        if (!options.AssembleOnlyWhenOverlap || segOverlap)
                        {
                            ahead = 3f;
                            segAppear = "Assemble";
                            assembleSegments++;
                        }
                        else
                        {
                            ahead = FadeInAheadForDensity(segPeak, options);
                            aheadUsedMin = Math.Min(aheadUsedMin, ahead);
                            aheadUsedMax = Math.Max(aheadUsedMax, ahead);
                            segAppear = "Fade";
                        }
                    }
                    else
                    {
                        ahead = FadeInAheadForDensity(segPeak, options);
                        aheadUsedMin = Math.Min(aheadUsedMin, ahead);
                        aheadUsedMax = Math.Max(aheadUsedMax, ahead);
                        behind = options.FadeOutBehind;
                        segAppear = options.OthersAppearAnimation;
                        segDisappear = options.DisappearAnimation;
                    }
"""
C_NEW = """                    if (segTier == 0)
                    {
                        // v2.50.74：聚合（聚拢）只给**真重合的格**（用户口径「有淡出的话就不必要
                        // 聚拢了，如果重叠才聚拢」）。Assemble = 球到前 3 拍聚回，不预隐藏。
                        denseSegments++;
                        assembleSegments++;
                        ahead = 3f;
                        behind = BeatsForDensity(segPeak, options);
                        behindUsedMin = Math.Min(behindUsedMin, behind);
                        behindUsedMax = Math.Max(behindUsedMax, behind);
                        segAppear = "Assemble";
                        segDisappear = "Fade";
                    }
                    else if (segTier == 1)
                    {
                        // 密格但不重合：出现走淡入（同其它段），淡出仍按密度自适应（同密格段）。
                        denseSegments++;
                        denseFadeSegments++;
                        ahead = FadeInAheadForDensity(segPeak, options);
                        aheadUsedMin = Math.Min(aheadUsedMin, ahead);
                        aheadUsedMax = Math.Max(aheadUsedMax, ahead);
                        behind = BeatsForDensity(segPeak, options);
                        behindUsedMin = Math.Min(behindUsedMin, behind);
                        behindUsedMax = Math.Max(behindUsedMax, behind);
                        segAppear = "Fade";
                        segDisappear = "Fade";
                    }
                    else
                    {
                        ahead = FadeInAheadForDensity(segPeak, options);
                        aheadUsedMin = Math.Min(aheadUsedMin, ahead);
                        aheadUsedMax = Math.Max(aheadUsedMax, ahead);
                        behind = options.FadeOutBehind;
                        segAppear = options.OthersAppearAnimation;
                        segDisappear = options.DisappearAnimation;
                    }
"""

D_OLD = """                    if (segS < 0)
                    {
                        segS = i;
                        segPeak = 0f;
                        segDense = denseTile[i];
                        segOverlap = overlapTile[i];
                    }

                    if (overlapTile[i])
                    {
                        segOverlap = true;
                    }

                    if (density[i] > segPeak)
"""
D_NEW = """                    if (segS < 0)
                    {
                        segS = i;
                        segPeak = 0f;
                        segTier = TierAt(i);
                    }

                    if (density[i] > segPeak)
"""

E_OLD = """                + "，两档（用户 2026-09-27 口径；v2.50.73 收窄聚合）：密格段（重复轨道提示）"
                + denseSegments + " 段 = 聚合（聚拢）" + assembleSegments + " 段（**仅真重合**：Assemble 球到前 3 拍聚回，不预隐藏）"
                + (denseSegments - assembleSegments > 0
                    ? " + 淡入 " + (denseSegments - assembleSegments) + " 段（不重合，走 Fade）" : "")
"""
E_NEW = """                + "，两档（用户 2026-09-27 口径；v2.50.74 聚合门控收到格级）：密格段（重复轨道提示）"
                + denseSegments + " 段 = 聚合（聚拢）" + assembleSegments + " 段（**仅真重合的格**：Assemble 球到前 3 拍聚回，不预隐藏）"
                + (denseFadeSegments > 0
                    ? " + 淡入 " + denseFadeSegments + " 段（不重合，走 Fade）" : "")
"""

F_OLD = """            // 打开 = 密格段里只有**真重合**（非相邻中心距 < OverlapRadius 的格子）才用聚合，
            // 其余密格段改用 Fade 淡入（淡出照旧按密度自适应），与「其它段」一致。
            // 关掉 = 退回 v2.50.72 口径（凡判密段都聚合）。
            internal bool AssembleOnlyWhenOverlap = true;
"""
F_NEW = """            // v2.50.74：判定是**逐格**的（不是段级）—— 只有该格自身「真重合」才进聚合格；
            // 段内含一个重合格并不会把整段拉成聚合（那正是 v2.50.73 在换算件上退化成
            //「全谱 84~88% 聚合、淡入只剩 2~12%」的原因，用户报「怎么没有淡入了」）。
            // 打开 = 密格只有自身真重合（非相邻中心距 < OverlapRadius）才用聚合，
            // 不重合的密格改用 Fade 淡入（淡出照旧按密度自适应），与「其它段」一致。
            // 关掉 = 退回 v2.50.72 口径（凡判密段都聚合）。
            internal bool AssembleOnlyWhenOverlap = true;
"""

patch(os.path.join(ROOT, "src", "TrackDensityAnimator.cs"),
      [(A_OLD, A_NEW), (B_OLD, B_NEW), (C_OLD, C_NEW), (D_OLD, D_NEW), (E_OLD, E_NEW), (F_OLD, F_NEW)])

# ---------------- src/Settings.cs ----------------
G_OLD = """        // ===== v2.50.73 聚合（聚拢）只在真重合时用 =====
        // 用户口径「这个要适当，有淡出的话就不必要聚拢了，如果重叠才聚拢」。承接 v2.50.30 的
        // 「这些地方不用轨道聚合动画，只要淡出淡入就行」：密格段的**出现动画**从「一律 Assemble(聚合)」
        // 收窄为「只有真重合（非相邻中心距 < TrackAnimOverlapRadius）才聚合」；纯角度密度、几何上不重叠的
        // 密格段改走 Fade 淡入（淡出仍按密度自适应）。关掉 = 退回 v2.50.72 的「凡判密就聚合」。
        public bool TrackDensityAssembleOnlyWhenOverlap = true;
"""
G_NEW = """        // ===== v2.50.73/74 聚合（聚拢）只在真重合时用（v2.50.74 收到格级）=====
        // 用户口径「这个要适当，有淡出的话就不必要聚拢了，如果重叠才聚拢」。承接 v2.50.30 的
        // 「这些地方不用轨道聚合动画，只要淡出淡入就行」：密格段的**出现动画**从「一律 Assemble(聚合)」
        // 收窄为「只有真重合（非相邻中心距 < TrackAnimOverlapRadius）才聚合」；纯角度密度、几何上不重叠的
        // 密格改走 Fade 淡入（淡出仍按密度自适应）。v2.50.73 的段级判定会让整段被一个重合格拉成聚合
        // （换算件实测 84~88% 全谱聚合、淡入只剩 2~12%），v2.50.74 起改成**逐格**判定。
        // 关掉 = 退回 v2.50.72 的「凡判密就聚合」。
        public bool TrackDensityAssembleOnlyWhenOverlap = true;
"""

patch(os.path.join(ROOT, "src", "Settings.cs"), [(G_OLD, G_NEW)])

# ---------------- Info.json ----------------
info = os.path.join(ROOT, "Info.json")
raw = io.open(info, "rb").read().decode("utf-8")
assert raw.count('"Version": "2.50.73"') == 1, "Info.json 版本号未命中"
io.open(info, "wb").write(raw.replace('"Version": "2.50.73"', '"Version": "2.50.74"').encode("utf-8"))
print("OK Info.json -> 2.50.74")

# ---------------- 残留检查 ----------------
src = io.open(os.path.join(ROOT, "src", "TrackDensityAnimator.cs"), "rb").read().decode("utf-8")
for bad in ("segDense", "segOverlap"):
    if bad in src:
        print("!! 仍有残留标识: %s" % bad)
        sys.exit(1)
print("OK 无 segDense / segOverlap 残留")
