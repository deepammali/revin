"""
Capture all 12 detail routes (+ warmups) for one or more vanities.

Runs each capture serially with a configurable inter-route sleep
(to stay under LinkedIn's rate limit). Writes one redacted JSON per
route per vanity under `revapi/captures/<vanity>/<slug>.json`.

Usage:
    python revapi/run_captures.py \\
        --vanities deepammali,shellybiswas \\
        --out-dir revapi/captures

The default order is the recommended one in `revapi/capture-order.md`.
You can change the order with `--order` and skip routes with `--skip`.

If any capture ends in `auth-fail` or `nav-error`, the script pauses
for 60s before continuing (so the next captures are not all poisoned
by the same auth failure).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from revapi.research.capture_one import capture_route  # noqa: E402
from revapi.research.redact import redact_capture  # noqa: E402
from revapi.research.routes import ROUTES, WARMUP_ROUTES  # noqa: E402


# Recommended order from `capture-order.md`
DEFAULT_ORDER: list[str] = [
    "main-profile",       # warmup 1
    "recent-activity",    # warmup 2
    "skills",             # 3
    "experience",         # 4
    "education",          # 5
    "recommendations",    # 6
    "about",              # 7
    "certifications",     # 8
    "projects",           # 9
    "volunteer",          # 10
    "honors",             # 11
    "languages",          # 12
    "featured",           # 13
    "activities-recent",  # 14
    "contact-info",       # 15
]


def _route_lookup(name: str):
    if name in ROUTES:
        return ROUTES[name]
    if name in WARMUP_ROUTES:
        return WARMUP_ROUTES[name]
    raise KeyError(f"Unknown route: {name}")


def main() -> int:
    p = argparse.ArgumentParser(description="Run all 12 detail-route captures per vanity")
    p.add_argument("--vanities", required=True,
                   help="Comma-separated list of vanities (e.g. 'deepammali,shellybiswas')")
    p.add_argument("--out-dir", type=Path, default=Path("revapi/captures"),
                   help="Root output directory (one subdir per vanity)")
    p.add_argument("--order", default=",".join(DEFAULT_ORDER),
                   help="Comma-separated route order (default: recommended order)")
    p.add_argument("--skip", default="",
                   help="Comma-separated route names to skip")
    p.add_argument("--storage-state", type=Path, default=Path("storage_state.json"))
    p.add_argument("--cookies-json", type=Path, default=Path("cookies.json"))
    p.add_argument("--headless", action="store_true")
    p.add_argument("--wait-ms", type=int, default=3000,
                   help="Post-navigation wait (ms) per route")
    p.add_argument("--no-scroll", action="store_true")
    p.add_argument("--inter-route-sleep", type=float, default=3.0,
                   help="Sleep between route captures (seconds). Bump if rate-limited.")
    p.add_argument("--auth-cooldown", type=float, default=60.0,
                   help="Sleep when a capture ends in auth-fail (seconds)")
    args = p.parse_args()

    vanities = [v.strip() for v in args.vanities.split(",") if v.strip()]
    order = [s.strip() for s in args.order.split(",") if s.strip()]
    skip = {s.strip() for s in args.skip.split(",") if s.strip()}
    order = [r for r in order if r not in skip]

    # Validate all routes
    for r in order:
        _route_lookup(r)

    total = len(vanities) * len(order)
    print(f"[run_captures] {len(vanities)} vanity(ies) × {len(order)} route(s) = {total} captures")
    print(f"[run_captures] order: {order}")
    print(f"[run_captures] skip: {skip}")
    print()

    index = 0
    for vanity in vanities:
        vdir = args.out_dir / vanity
        vdir.mkdir(parents=True, exist_ok=True)
        for route_name in order:
            index += 1
            route_entry = _route_lookup(route_name)
            slug = route_entry["slug"]
            out = vdir / f"{slug}.json"

            print(f"[{index}/{total}] {vanity}/{route_name} → {out.name}", flush=True)
            t0 = time.time()
            try:
                capture = capture_route(
                    vanity, route_name,
                    storage_state=args.storage_state,
                    cookies_json=args.cookies_json,
                    headless=args.headless,
                    wait_ms=args.wait_ms,
                    scroll=not args.no_scroll,
                )
            except Exception as e:
                print(f"  ERROR: {e}", flush=True)
                if "auth" in str(e).lower() or "credentials" in str(e).lower():
                    print(f"  auth-fail: sleeping {args.auth_cooldown}s", flush=True)
                    time.sleep(args.auth_cooldown)
                continue

            redacted = redact_capture(capture)
            out.write_text(json.dumps(redacted, indent=2))

            outcome = capture["meta"]["outcome"]
            matched = capture["meta"]["matched_prediction"] or "(no match)"
            duration = capture["meta"]["duration_ms"]
            print(f"  outcome={outcome}  duration={duration}ms  matched={matched}", flush=True)
            print(f"  wrote {out}", flush=True)

            if outcome in ("auth-fail", "nav-error"):
                print(f"  cooldown: sleeping {args.auth_cooldown}s", flush=True)
                time.sleep(args.auth_cooldown)
            else:
                time.sleep(args.inter_route_sleep)

    print(f"\n[run_captures] done. {index} captures written under {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
