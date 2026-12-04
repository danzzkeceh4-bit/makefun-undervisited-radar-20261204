#!/usr/bin/env python3
"""Undervisited Radar — rank the next Roblox breakout.

Reads one Roblox snapshot from /input/<id>.in and writes a ranked shortlist
of at most 10 game ids predicted to pass 100,000 visits within 30 days to
/output/<id>.out, as one line of JSON: {"ranked": [...]}.

Method (calibrated on the 12 public practice snapshots):
  * Only games with fewer than 25,000 visits are eligible.
  * For each game we estimate its recent daily level (median of the last
    five non-zero daily counts, robust to one-day spikes) and its recent
    growth (log-linear slope over the last 7 days).
  * The 30-day outlook of a game is summarised by the multiplier
    m = (average daily visits over the next 30 days) / (recent level).
    From the practice data we measured the empirical distribution of m
    inside buckets keyed by slope (and, for established games, by whether
    the last day jumped) and, for very young games, by level.  A game
    breaks out when m clears need = (100000 - visits) / (30 * level),
    so P(breakout) is the tail probability of its bucket distribution
    above that need, shifted by a staying-power factor built from the
    favorites ratio and the average session length.
  * Games are ranked by P(breakout) descending, ties broken by projected
    total visits and then by id, so the order is fully deterministic.
  * A pick needs P(breakout) >= 0.15, and if even the best candidate is
    below 0.15 the answer is the empty list: a week with no plausible
    breakout must not be guessed at, because any pick there scores zero.
  * A snapshot with five or fewer eligible games (the tiny worked
    example) is answered with its single best candidate.

Only the Python standard library is used. No randomness, no clock, no
network, no reads outside /input: two runs on the same input produce
byte-identical output.
"""

import json
import math
import os

INPUT_DIR = os.environ.get("RADAR_INPUT_DIR", "/input")
OUTPUT_DIR = os.environ.get("RADAR_OUTPUT_DIR", "/output")

ELIGIBLE_VISITS = 25000
BREAKOUT_VISITS = 100000
FORECAST_DAYS = 30
MAX_PICKS = 10
PICK_FLOOR = 0.15
GATE = 0.15
TINY_SNAPSHOT = 5

# Empirical 30-day multiplier distributions, measured on the 12 public
# practice snapshots (future average daily visits / recent level).
# Each list holds the 0th, 5th, ..., 100th percentiles of the multiplier
# inside one bucket of games.
#
# Established games (7+ non-zero days, older than 4 days) are bucketed by
# their 7-day log slope and by whether the last day jumped (>= 1.5x the
# median of the previous days):
#   E0 slope < -0.05, E1 -0.05..0.05, E2 0.05..0.12,
#   E3 0.12..0.20, E4 0.20..0.30, E5 slope > 0.30; H/L = jump high/low.
# Very young games (age <= 4 days, at most 5 non-zero days) are bucketed
# by recent level: Y0 <300, Y1 300..600, Y2 600..1000, Y3 1000..1600,
# Y4 >= 1600.
MULT_QUANTILES = {
    "E0": [0.074, 0.24, 0.282, 0.308, 0.331, 0.351, 0.379, 0.405, 0.42,
           0.457, 0.485, 0.522, 0.574, 0.621, 0.66, 0.738, 0.803, 0.936,
           1.135, 1.434, 58.161],
    "E1": [0.194, 0.452, 0.516, 0.589, 0.633, 0.682, 0.727, 0.779, 0.827,
           0.873, 0.928, 0.983, 1.046, 1.121, 1.192, 1.279, 1.403, 1.572,
           1.806, 2.462, 82.755],
    "E2": [0.158, 0.58, 0.671, 0.742, 0.846, 0.926, 0.993, 1.099, 1.179,
           1.278, 1.39, 1.492, 1.616, 1.769, 1.918, 2.161, 2.539, 3.207,
           4.042, 5.823, 53.684],
    "E3H": [0.646, 1.257, 1.504, 1.757, 2.087, 2.335, 2.514, 2.7, 2.925,
            3.196, 3.371, 3.717, 3.866, 4.761, 5.435, 6.351, 6.941, 8.391,
            10.247, 13.912, 41.263],
    "E3L": [0.184, 0.219, 0.247, 0.294, 0.341, 0.705, 1.108, 1.294, 1.456,
            2.007, 2.175, 2.329, 3.015, 3.769, 4.843, 6.274, 7.439, 8.646,
            12.128, 15.057, 18.462],
    "E4H": [0.219, 0.999, 1.164, 1.24, 1.411, 1.635, 2.019, 2.608, 3.26,
            3.677, 3.796, 5.1, 5.822, 7.912, 9.775, 11.002, 13.791, 18.01,
            20.032, 24.817, 32.09],
    "E4L": [0.079, 0.08, 0.082, 0.087, 0.09, 0.092, 0.093, 0.113, 0.168,
            0.191, 0.197, 0.23, 0.254, 0.262, 0.285, 0.316, 0.323, 0.34,
            0.375, 0.47, 0.597],
    "E5H": [0.069, 0.1, 0.131, 0.144, 0.167, 0.194, 0.242, 0.314, 0.423,
            0.547, 0.831, 1.072, 1.324, 1.509, 1.728, 1.845, 2.176, 2.533,
            2.784, 3.83, 7.637],
    "E5L": [0.084, 0.089, 0.09, 0.091, 0.111, 0.119, 0.129, 0.151, 0.172,
            0.179, 0.186, 0.203, 0.225, 0.242, 0.254, 0.264, 0.283, 0.306,
            0.377, 0.666, 2.962],
    "Y0": [0.212, 0.293, 0.361, 0.434, 0.464, 0.518, 0.613, 0.681, 0.77,
           0.813, 0.908, 1.017, 1.192, 1.352, 1.497, 1.828, 2.882, 3.357,
           5.852, 9.023, 115.501],
    "Y1": [0.208, 0.266, 0.343, 0.384, 0.457, 0.572, 0.589, 0.664, 0.718,
           0.774, 0.953, 1.087, 1.248, 1.431, 1.737, 1.872, 2.114, 2.3,
           2.978, 4.969, 7.57],
    "Y2": [0.272, 0.329, 0.349, 0.418, 0.443, 0.51, 0.594, 0.653, 0.706,
           0.754, 0.903, 1.048, 1.273, 1.658, 1.87, 2.0, 2.272, 3.656,
           6.933, 15.503, 25.54],
    "Y3": [0.243, 0.254, 0.297, 0.348, 0.353, 0.368, 0.419, 0.436, 0.456,
           0.52, 0.568, 0.637, 0.758, 0.949, 1.177, 1.506, 1.548, 1.977,
           2.26, 2.727, 4.276],
    "Y4": [0.163, 0.2, 0.227, 0.24, 0.257, 0.276, 0.297, 0.303, 0.306,
           0.311, 0.316, 0.322, 0.334, 0.371, 0.414, 0.433, 0.468, 0.52,
           0.668, 1.006, 1.507],
}


def median(values):
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2:
        return float(ordered[mid])
    return 0.5 * (ordered[mid - 1] + ordered[mid])


def log_slope(daily, window=7):
    """Slope of log(daily visits) over the last `window` days (least
    squares on the non-zero days only)."""
    points = [(i, math.log(v)) for i, v in enumerate(daily[-window:]) if v > 0]
    if len(points) < 2:
        return 0.0
    n = len(points)
    sx = sum(p[0] for p in points)
    sy = sum(p[1] for p in points)
    sxx = sum(p[0] * p[0] for p in points)
    sxy = sum(p[0] * p[1] for p in points)
    denom = n * sxx - sx * sx
    if denom == 0:
        return 0.0
    return (n * sxy - sx * sy) / denom


def tail_prob(quantiles, x):
    """P(multiplier >= x) from the 21 stored percentiles, linearly
    interpolated. Deterministic; no smoothing beyond the interpolation."""
    if x <= quantiles[0]:
        return 1.0
    if x >= quantiles[-1]:
        return 0.0
    steps = len(quantiles) - 1
    for i in range(steps):
        lo, hi = quantiles[i], quantiles[i + 1]
        if lo <= x <= hi:
            if hi == lo:
                continue
            frac = (x - lo) / (hi - lo)
            return 1.0 - (i + frac) / steps
    return 0.0


def staying_power(game):
    """How much a game's engagement argues its growth will last:
    favorites ratio and average session length, each clipped to the
    range seen in practice, combined into one factor in [0.35, 1.8]."""
    visits = max(game["visits"], 1)
    fav_ratio = game["favorites"] / visits
    fav_factor = 0.4 + 9.0 * min(fav_ratio, 0.12)
    session = game["avg_session_min"]
    session_norm = min(max((session - 8.0) / 12.0, 0.0), 1.0)
    session_factor = 0.65 + 0.45 * session_norm
    return max(0.35, min(1.8, fav_factor * session_factor))


def bucket_key(game, level, slope, jump):
    daily = game["daily_visits"]
    nonzero = sum(1 for v in daily if v > 0)
    if game["days_since_release"] <= 4 and nonzero <= 5:
        if level < 300:
            return "Y0"
        if level < 600:
            return "Y1"
        if level < 1000:
            return "Y2"
        if level < 1600:
            return "Y3"
        return "Y4"
    if slope < -0.05:
        return "E0"
    if slope < 0.05:
        return "E1"
    if slope < 0.12:
        return "E2"
    if slope < 0.20:
        return "E3H" if jump >= 1.5 else "E3L"
    if slope < 0.30:
        return "E4H" if jump >= 1.5 else "E4L"
    return "E5H" if jump >= 1.5 else "E5L"


def score_games(games):
    """Return [(p_breakout, projected_total, game_id)] sorted best first."""
    scored = []
    for game in games:
        visits = game["visits"]
        if visits >= ELIGIBLE_VISITS:
            continue
        daily = game["daily_visits"]
        nonzero = [v for v in daily if v > 0]
        if not nonzero:
            continue
        # Recent level: median of the last five non-zero days. A median
        # ignores a single spike day instead of being carried by it.
        level = median(nonzero[-5:])
        if level <= 0:
            continue
        slope = log_slope(daily, 7)
        previous = median(nonzero[:-1][-6:]) if len(nonzero) >= 2 else level
        jump = (daily[-1] / previous) if previous > 0 else 1.0
        key = bucket_key(game, level, slope, jump)
        quantiles = MULT_QUANTILES[key]
        # Multiplier the game needs to reach 100k visits in 30 days,
        # discounted by its staying power.
        need = (BREAKOUT_VISITS - visits) / (FORECAST_DAYS * level)
        need /= staying_power(game)
        p_breakout = tail_prob(quantiles, need)
        # Tie-break: projected total at the bucket's median multiplier.
        projected = visits + level * FORECAST_DAYS * quantiles[10]
        scored.append((p_breakout, projected, game["id"]))
    scored.sort(key=lambda item: (-item[0], -item[1], item[2]))
    return scored


def rank(snapshot):
    games = snapshot.get("games", [])
    scored = score_games(games)
    if not scored:
        return []
    if len(scored) <= TINY_SNAPSHOT:
        return [scored[0][2]]
    if scored[0][0] < GATE:
        return []
    return [game_id for p, _, game_id in scored if p >= PICK_FLOOR][:MAX_PICKS]


def main():
    names = sorted(
        name for name in os.listdir(INPUT_DIR) if name.endswith(".in")
    )
    if not names:
        return
    in_name = names[0]
    case_id = in_name[: -len(".in")]
    with open(os.path.join(INPUT_DIR, in_name), "r", encoding="utf-8") as fh:
        snapshot = json.load(fh)
    ranked = rank(snapshot)
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    out_path = os.path.join(OUTPUT_DIR, case_id + ".out")
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"ranked": ranked}) + "\n")


if __name__ == "__main__":
    main()
