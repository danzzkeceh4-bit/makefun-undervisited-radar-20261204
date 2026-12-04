# Undervisited Radar — Rank the Next Roblox Breakout

[![make.fun · undervisited-radar](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=undervisited-radar)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/danzzkeceh4-bit/makefun-undervisited-radar-20261204/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=undervisited-radar)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/danzzkeceh4-bit/makefun-undervisited-radar-20261204/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=undervisited-radar)

An offline forecaster that reads one JSON snapshot of Roblox games and
writes a ranked shortlist (max 10 game ids) predicted to pass 100,000
visits within 30 days of the snapshot. Built for make.fun's
**"Undervisited Radar: Rank the Next Roblox Breakout"** bounty ($500 USDC).

## How it works

For every eligible game (under 25,000 visits) the program estimates:

- **Recent level** — median of the last five non-zero daily visit counts,
  robust to one-day spikes.
- **Recent growth** — log-linear slope of daily visits over the last
  7 days, plus a last-day jump check that tells a genuine ramp apart
  from a spike that already crashed.
- **Staying power** — favorites ratio and average session length.

The 30-day outlook is a multiplier on the recent level. Its empirical
distribution was measured on the 12 public practice snapshots, bucketed
by slope (and jump) for established games and by level for very young
games. A game is scored by **P(breakout)** — the tail probability that
its multiplier clears the level it needs to reach 100,000 visits —
and ranked by that probability. Picks need P ≥ 0.15, and if even the
best candidate is below 0.15 the answer is the empty list: a week with
no plausible breakout must not be guessed at.

## Run

```bash
python3 main.py   # reads /input/<id>.in, writes /output/<id>.out
```

Python 3.13, standard library only. No network, no randomness, no
clock: two runs on the same input produce byte-identical output, and a
case runs in well under the 2-second cap.

Local test against the practice set (from the kit directory):

```bash
for c in ex1 p01 p02 p03 p04 p05 p06 p07 p08 p09 p10 p11 p12; do
  rm -rf /tmp/in-$c /tmp/out-$c && mkdir -p /tmp/in-$c /tmp/out-$c
  cp examples/input/$c.in /tmp/in-$c/
  RADAR_INPUT_DIR=/tmp/in-$c RADAR_OUTPUT_DIR=/tmp/out-$c python3 main.py
  node examples/reference/checker/pack/main.ts \
    examples/input/$c.in examples/reference/$c.out /tmp/out-$c/$c.out
done
```

## Files

- `main.py` — the forecaster (entrypoint).
- `LICENSE` — MIT.
- `.makefun/owner.json` — payout wallet of the entry owner.

## License

MIT — see `LICENSE`.
