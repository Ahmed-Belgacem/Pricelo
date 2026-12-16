"""Pricelo scheduler: incremental per-store crawl scheduler.

Each store runs on its own cadence (default every CRAWL_INTERVAL_MINUTES,
overridable per store via CRAWL_INTERVAL_<SLUG>_MINUTES or STORE_INTERVALS).
A state file records each store's last successful run so partial/interrupted
passes don't shift everything. The offer matcher runs once after the due stores.

Diff-based spiders (megapc etc.) make a full pass cost ~1 cheap catalogue call
+ detail fetches only for brand-new products, so their interval can be short.

Usage:
    python -m scheduler.run                # run every store that is due now
    python -m scheduler.run --loop         # check every STATS/sleep minute
    python -m scheduler.run --store megapc # force one store now
"""
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRAPER_DIR = os.path.join(REPO, "scrapers")
LOCK_FILE = os.path.join(REPO, "scheduler", ".crawl.lock")
STATE_FILE = os.path.join(REPO, "scheduler", ".crawl_state.json")
CHECK_EVERY_SEC = int(os.getenv("CRAWL_CHECK_EVERY_SEC", "60"))

CRAWL_INTERVAL_MINUTES = int(os.getenv("CRAWL_INTERVAL_MINUTES", "120"))
STORES = os.getenv(
    "CRAWL_STORES",
    "tunisianet,scoopgaming,sbsinformatique,megapc,mytek,spacenet",
).split(",")
# Per-store default intervals (minutes). Diff-based stores crawl cheaply.
STORE_INTERVALS = {
    "megapc": int(os.getenv("CRAWL_INTERVAL_MEGAPC_MINUTES", "60")),
}
# Matcher runs after the due stores and processes all remaining unmatched offers.
MATCH_BATCH_LIMIT = int(os.getenv("MATCH_BATCH_LIMIT", "10000"))


def _now_epoch():
    return time.time()


def _load_state():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_state(state):
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f)
    os.replace(tmp, STATE_FILE)


def acquire_lock():
    if os.path.exists(LOCK_FILE):
        try:
            with open(LOCK_FILE) as f:
                data = json.load(f)
            age_min = (time.time() - data.get("started", 0)) / 60
            if data.get("pid") and _pid_alive(data["pid"]) and age_min < 360:
                print(f"[scheduler] lock held by pid {data['pid']} — skipping")
                return False
            print("[scheduler] stale/old lock found — taking over")
        except (ValueError, OSError):
            print("[scheduler] unreadable lock — taking over")
    with open(LOCK_FILE, "w") as f:
        json.dump({"pid": os.getpid(), "started": time.time()}, f)
    return True


def release_lock():
    try:
        os.remove(LOCK_FILE)
    except OSError:
        pass


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False
    except Exception:
        return True


def interval_minutes(slug):
    # STORE_INTERVALS honors per-store env; fold any existing env override.
    return STORE_INTERVALS.get(slug, CRAWL_INTERVAL_MINUTES)


def run_store(slug: str):
    from os import environ
    print(f"[scheduler] crawling {slug} @ {datetime.now(timezone.utc).isoformat()}")
    env = dict(environ)
    env["SPIDER"] = slug
    proc = subprocess.run(
        [sys.executable, "-m", "scrapy", "crawl", slug],
        cwd=SCRAPER_DIR,
        env=env,
    )
    return proc.returncode


def run_match():
    """Run the normaliser to match newly crawled offers into canonical products."""
    print("[scheduler] running offer matcher (match_unmatched)...")
    proc = subprocess.run(
        [sys.executable, "-m", "normalizer.normalize", "--limit", str(MATCH_BATCH_LIMIT)],
        cwd=REPO,
    )
    if proc.returncode == 0:
        print("[scheduler] matcher finished OK")
    else:
        print(f"[scheduler] matcher exited with code {proc.returncode}")


def run_pass(force_store=None):
    if not acquire_lock():
        return
    try:
        state = _load_state()
        due = []
        now = _now_epoch()
        for slug in STORES:
            if force_store and slug != force_store:
                continue
            if force_store:
                due.append(slug)
                print(f"[scheduler] {slug} forced (bypassing interval)")
                continue
            last = state.get(slug, {}).get("last_run", 0)
            iv = interval_minutes(slug) * 60
            if now - last >= iv:
                due.append(slug)
            else:
                left = int(iv - (now - last)) // 60
                print(f"[scheduler] {slug} not due (next in ~{left} min)")

        if not due:
            print("[scheduler] nothing due this pass")
            return

        ok = True
        for slug in due:
            code = run_store(slug)
            if code != 0:
                ok = False
            state[slug] = {
                "last_run": now,
                "status": "ok" if code == 0 else "error",
                "run_at": datetime.fromtimestamp(now, timezone.utc).isoformat(),
            }
            _save_state(state)
        print("[scheduler] crawl pass complete", "OK" if ok else "with errors")
        run_match()
    finally:
        release_lock()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--store", default=None, help="force a single store now")
    args = ap.parse_args()

    if not args.loop:
        run_pass(force_store=args.store)
        return

    print(f"[scheduler] loop every {CHECK_EVERY_SEC}s; "
          f"default interval {CRAWL_INTERVAL_MINUTES} min")
    while True:
        run_pass()
        time.sleep(CHECK_EVERY_SEC)


if __name__ == "__main__":
    main()