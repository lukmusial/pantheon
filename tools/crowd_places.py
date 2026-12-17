"""How the audience really sits: ue/Colosseum/Content/Data/crowd_places.bin, read by AColosseumCrowd beside
seats.bin (same order; float32 along, fore, turn, empty per seat; Unreal centimetres and degrees).

The seats of seats.bin stand on a grid, 0.44 m apart in exact columns. The benches were continuous stone, so:
  - people sit in small groups: one, two or three draw together (up to GROUP m each towards the group's middle)
    and turn towards one another (up to TURN degrees), with the room they leave between the groups;
  - everyone sits a little off his place besides (ALONG m along the row, FORE m fore and aft, a few degrees);
    the rows are worked out one by one, so the columns up the tiers are gone;
  - places stay empty: singly and in runs of two to four, by a noise along the row, fewer on the podium and in
    the knights' rows, more at the ends of a wedge (by the stairs) and in the upper tiers.
A seat at the end of a run (by a stair or an opening) is only ever moved inwards. along is measured along the
row to the figure's left, fore towards the arena, turn anticlockwise seen from above (Unreal's yaw).

    python3 tools/crowd_places.py [share of empty places, default 0.10]
"""
import math
import os
import struct
import sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA = os.path.join(ROOT, "ue", "Colosseum", "Content", "Data")
GROUP, ALONG, FORE, TURN, SPIN = 0.075, 0.035, 0.05, 20.0, 7.0
NEAREST = 0.33                  # two neighbours never sit closer than this (m)
EMPTY_BY_TIER = (0.45, 1.0, 1.35, 1.5, 1.6)      # how much more often a place is empty, by tier (the podium: 0.15)


def main():
    share = float(sys.argv[1]) if len(sys.argv) > 1 else 0.10
    s = np.fromfile(os.path.join(DATA, "seats.bin"), np.float32).reshape(-1, 6)
    n = len(s)
    rng = np.random.default_rng(11)
    pos = s[:, :2].astype(np.float64) / 100.0
    yaw = np.radians(s[:, 3].astype(np.float64))
    left = np.stack((np.sin(yaw), -np.cos(yaw)), 1)         # the figure's left in Unreal's plan (y runs to its right)
    tier = np.round(s[:, 4]).astype(int)
    # runs: seats that follow one another along a row
    step = np.linalg.norm(pos[1:] - pos[:-1], axis=1)
    joined = (step < 0.62) & (tier[1:] == tier[:-1]) & (np.abs(s[1:, 2] - s[:-1, 2]) < 1.0)
    starts = np.concatenate(([0], np.where(~joined)[0] + 1, [n]))
    along, fore, turn, empty = np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n, bool)
    # empty places: a slow noise along each run (runs of empties) and a quick one (single ones)
    weight = np.array([EMPTY_BY_TIER[t] for t in tier])
    weight[(tier == 0) & (s[:, 2] < 470.0)] = 0.15
    slow, quick, edge = np.zeros(n), rng.random(n), np.zeros(n)
    for a, b in zip(starts[:-1], starts[1:]):
        m = b - a
        knots = rng.random(m // 4 + 3)
        x = np.arange(m) / 4.0 + rng.random()
        i = np.floor(x).astype(int)
        f = x - i
        f = f * f * (3 - 2 * f)
        slow[a:b] = knots[i] * (1 - f) + knots[i + 1] * f
        d = np.minimum(np.arange(m), m - 1 - np.arange(m))
        edge[a:b] = np.clip(1.0 - d / 3.0, 0.0, 1.0)             # 1 at the run's end, 0 from the fourth seat in
    score = (0.65 * slow + 0.35 * quick) - 0.10 * edge
    lo, hi = 0.0, 1.0
    for _ in range(40):                                          # the threshold that gives the share asked for
        mid = (lo + hi) / 2
        got = np.mean(score < mid * (0.55 + 0.45 * weight / weight.mean()))
        lo, hi = (mid, hi) if got < share else (lo, mid)
    empty = score < lo * (0.55 + 0.45 * weight / weight.mean())
    # groups among those who are there, between the empties and the runs' ends
    closest = 9.0
    for a, b in zip(starts[:-1], starts[1:]):
        if b - a < 2:
            continue
        sign = 1.0 if np.dot(pos[a + 1] - pos[a], left[a]) > 0 else -1.0      # does the file run to the figures' left?
        i = a
        while i < b:
            if empty[i]:
                i += 1
                continue
            j = i
            while j < b and not empty[j]:
                j += 1
            k = i
            while k < j:                                         # seats i..j-1 sit side by side: cut into groups
                size = min(int(rng.choice((1, 2, 3), p=(0.30, 0.42, 0.28))), j - k)
                middle = (size - 1) / 2.0
                for q in range(size):
                    off = middle - q                             # places towards the group's middle, along the file
                    pull = np.sign(off) * min(abs(off), 1.0) * GROUP * rng.uniform(0.6, 1.0)
                    along[k + q] = sign * pull
                    turn[k + q] = -np.sign(off) * sign * TURN * rng.uniform(0.45, 1.0) * (1.0 if size > 1 else 0.0)
                k += size
            i = j
        idx = np.arange(a, b)
        along[idx] += rng.uniform(-ALONG, ALONG, b - a)
        fore[idx] = rng.uniform(-FORE, FORE, b - a)
        turn[idx] += rng.uniform(-SPIN, SPIN, b - a)
        # the ends only inwards; neighbours not too close
        along[a] = sign * max(sign * along[a], 0.0)
        along[b - 1] = sign * min(sign * along[b - 1], 0.0)
        for _ in range(3):
            for q in range(a, b - 1):
                gap = step[q] + sign * (along[q + 1] - along[q])
                if gap < NEAREST and not (empty[q] or empty[q + 1]):
                    fix = (NEAREST - gap) / 2
                    along[q] -= sign * fix
                    along[q + 1] += sign * fix
        there = ~(empty[a:b - 1] | empty[a + 1:b])
        gaps = (step[a:b - 1] + sign * (along[a + 1:b] - along[a:b - 1]))[there]
        if len(gaps):
            closest = min(closest, gaps.min())
    tiers4 = tier == 4
    fore[tiers4] = rng.uniform(-0.15, 0.15, int(tiers4.sum()))   # the standing room: no bench to sit against
    out = np.stack((along * 100.0, fore * 100.0, turn, empty.astype(np.float64)), 1).astype(np.float32)
    out.tofile(os.path.join(DATA, "crowd_places.bin"))
    runs = []
    for a, b in zip(starts[:-1], starts[1:]):
        e = empty[a:b].astype(int)
        r = np.diff(np.concatenate(([0], e, [0])))
        runs += list(np.where(r == -1)[0] - np.where(r == 1)[0])
    runs = np.array(runs)
    print("places %d, empty %.1f %% (by tier %s); runs of empties: 1: %d, 2-4: %d, longer: %d; neighbours no closer than %.2f m; shift along up to %.2f m" % (
        n, 100 * empty.mean(), " ".join("%.0f" % (100 * empty[tier == t].mean()) for t in range(5)), (runs == 1).sum(),
        ((runs >= 2) & (runs <= 4)).sum(), (runs > 4).sum(), closest, np.abs(along).max()))


main()
