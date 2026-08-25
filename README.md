# Release watchdog for self-hosted agents — working demo

OpenClaw and Hermes Agent ship fast. A release can change tool behaviour, rename a config
key, or tighten a permission — and a setup that worked yesterday quietly stops working.

The failure is silent. The daemon is up, the port is open, and the agent just does the wrong
thing. You find out from a customer on a Saturday, or you find out from this, on a Tuesday.

This is that watchdog. It runs. The output in `SAMPLE-RUN.txt` is a real run.

## What it does

- Polls the upstream release feed for each watched repo. Public API, no auth.
- Compares against the last version recorded on disk.
- On a change: writes a dated alert file naming what moved, and exits **10**, so cron,
  launchd or CI can branch on it.

## What it deliberately does not do

**It does not auto-update.** An unattended agent that upgrades itself unattended is a way to
break production while nobody is watching. It tells you; you decide, and you upgrade one host
first.

**It does not report "OK" into a channel nobody reads.** Silence is the healthy state. A
watchdog that pings you every hour to say nothing happened gets muted within a week, and then
it is not a watchdog any more.

## It ships with its own red test

```
python3 watchdog.py --reset-to openclaw/openclaw v2026.5.0
```

That forces a stale version on purpose so you can watch the alert fire.

A watchdog that has only ever printed "unchanged" is indistinguishable from one that is not
looking. Break it deliberately before you trust its silence. `SAMPLE-RUN.txt` shows both
states: green, then red.

## First run, real finding

On its first real run against a live setup it found the installed Hermes Agent sitting on
`2026.7.1` while upstream had already shipped `2026.8.19`. Nothing was broken, nothing had
alerted, and nobody had noticed. That is the whole point: the gap is invisible until
something asks the question on a schedule.

## Usage

```bash
python3 watchdog.py --check                  # poll, record, alert on change   (exit 10 = changed)
python3 watchdog.py --status                 # what is currently recorded
python3 watchdog.py --reset-to <repo> <tag>  # force a stale state, to see it fire
```

Watched repos are the `WATCHED` list at the top of `watchdog.py`. Any GitHub repo works.

## Files

- `watchdog.py` — the whole thing, no dependencies beyond the standard library
- `SAMPLE-RUN.txt` — a real run: green, then broken on purpose, then the alert it wrote
