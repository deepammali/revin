"""
Probe the in-profile "Part" SDUI components for one vanity.

Each Part is a `componentId` for the SDUI component endpoint. Parts
1, 5, and Activity are already verified to return data. Parts 2, 3, 4,
6 and `profileCardsAboveActivity` are predicted but unverified. This
script fires a POST to each one and records whether it returned a
non-empty JSON response.

If a Part returns 200 with a real body, the body is preserved (redacted)
in the output capture file. This lets us determine which fields each
Part contributes.

Usage:
    python revapi/probe_components.py --vanity deepammali
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_ENGINE_DIR = _PROJECT_ROOT / "engine"
for p in (str(_PROJECT_ROOT), str(_ENGINE_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from scraper.browser import BrowserManager  # noqa: E402
from scraper.config import DEFAULT_CONFIG  # noqa: E402

from revapi.research.redact import redact_capture  # noqa: E402
from revapi.research.routes import PART_PROBES  # noqa: E402


def _authenticate_context(ctx, storage_state: Path, cookies_json: Path) -> None:
    if storage_state.exists():
        state = json.loads(storage_state.read_text())
        cookies = state.get("cookies", [])
        if cookies:
            ctx.add_cookies(cookies)
            return
    if cookies_json.exists():
        raw = json.loads(cookies_json.read_text())
        cookies = raw.get("cookies", []) if isinstance(raw, dict) else raw
        if cookies:
            ctx.add_cookies(cookies)
            return
    raise RuntimeError("No auth source found.")


def _csrf_from_cookies(cookies: list[dict]) -> str | None:
    for c in cookies:
        if c.get("name") == "JSESSIONID":
            v = c.get("value", "")
            if v.startswith('"') and v.endswith('"'):
                v = v[1:-1]
            return v
    return None


def _probe_one(ctx, vanity: str, component_id: str, csrf: str) -> dict:
    """POST to the SDUI component endpoint and return the response + meta."""
    page = ctx.new_page()
    page_instance = page.evaluate("""() => {
      const m = document.querySelector('meta[name="page-instance"]');
      return m ? m.getAttribute('content') : null;
    }""")
    if not page_instance:
        page.close()
        return {
            "ok": False,
            "component_id": component_id,
            "error": "no page-instance meta on landing page (auth issue?)",
        }
    # We send the request via context.request (not page.goto) because the
    # SDUI component endpoint is not a navigation — it's an XHR. context.request
    # uses the same cookie store as the page but doesn't navigate.
    url = "https://www.linkedin.com/flagship-web/rsc-action/actions/component"
    params = {"componentId": component_id}
    payload = {
        "isSelfView": False,
        "vanityName": vanity,
        "profileComponentState": {"profileId": vanity},
        "screenId": "com.linkedin.sdui.flagshipnav.profile.Profile",
    }
    headers = {
        "csrf-token": csrf,
        "x-li-page-instance": page_instance,
        "x-restli-protocol-version": "2.0.0",
        "accept": "application/json",
        "content-type": "application/json",
        "origin": "https://www.linkedin.com",
        "referer": f"https://www.linkedin.com/in/{vanity}/",
    }
    started = time.time()
    response = ctx.request.post(url, params=params, data=json.dumps(payload), headers=headers, timeout=30)
    duration = int((time.time() - started) * 1000)
    body_text = ""
    try:
        body_text = response.text()
    except Exception:
        pass
    body_json = None
    try:
        body_json = response.json()
    except Exception:
        pass
    page.close()
    return {
        "ok": True,
        "component_id": component_id,
        "status": response.status,
        "url": response.url,
        "duration_ms": duration,
        "body_text": body_text,
        "body_json": body_json,
    }


def main() -> int:
    p = argparse.ArgumentParser(description="Probe Part SDUI components for one vanity")
    p.add_argument("--vanity", required=True, help="LinkedIn vanity")
    p.add_argument("--out-dir", type=Path, default=Path("revapi/captures"))
    p.add_argument("--storage-state", type=Path, default=Path("storage_state.json"))
    p.add_argument("--cookies-json", type=Path, default=Path("cookies.json"))
    p.add_argument("--headless", action="store_true")
    p.add_argument("--warmup-url", default=None,
                   help="URL to load before probing (default: <vanity>/)")
    p.add_argument("--inter-probe-sleep", type=float, default=2.0)
    args = p.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    vdir = args.out_dir / args.vanity
    vdir.mkdir(parents=True, exist_ok=True)

    cfg = DEFAULT_CONFIG.browser
    cfg = type(cfg)(**{**cfg.__dict__, "headless": args.headless or cfg.headless})

    with BrowserManager(cfg) as bm:
        with bm.new_context() as ctx:
            _authenticate_context(ctx, args.storage_state, args.cookies_json)
            cookies = ctx.cookies()
            csrf = _csrf_from_cookies(cookies)
            if not csrf:
                print("ERROR: no JSESSIONID cookie in context (auth issue)", file=sys.stderr)
                return 1

            warmup_url = args.warmup_url or f"https://www.linkedin.com/in/{args.vanity}/"
            # We must load the page once so that the meta[name=page-instance]
            # is populated and we can extract a valid x-li-page-instance.
            page = ctx.new_page()
            try:
                page.goto(warmup_url, wait_until="domcontentloaded", timeout=cfg.timeout)
                page.wait_for_timeout(2000)
            except Exception as e:
                print(f"WARN: warmup navigation failed: {e}", file=sys.stderr)
            page.close()

            for slug, component_id in PART_PROBES.items():
                out = vdir / f"part-probe-{slug}.json"
                print(f"[probe] {slug} → {out.name}", flush=True)
                try:
                    result = _probe_one(ctx, args.vanity, component_id, csrf)
                except Exception as e:
                    print(f"  ERROR: {e}", flush=True)
                    result = {"ok": False, "component_id": component_id, "error": str(e)}
                redacted = redact_capture({"meta": {"vanity": args.vanity, "probe": slug},
                                           "result": result})
                out.write_text(json.dumps(redacted, indent=2))
                if result.get("ok") and 200 <= result.get("status", 0) < 300:
                    body = result.get("body_json")
                    if isinstance(body, dict):
                        keys = list(body.keys())
                        print(f"  status={result['status']} duration={result['duration_ms']}ms body_keys={keys[:5]}", flush=True)
                    else:
                        text_len = len(result.get("body_text") or "")
                        print(f"  status={result['status']} duration={result['duration_ms']}ms body_text_len={text_len}", flush=True)
                else:
                    print(f"  status={result.get('status', '?')} (not ok)", flush=True)
                time.sleep(args.inter_probe_sleep)

    print(f"\n[probe_components] done. {len(PART_PROBES)} probes written under {vdir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
