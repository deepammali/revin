# Header & Cookie Requirements

Every Voyager / SDUI call needs the same set of auth artifacts. This file documents what they are, where they come from, and how to read them from a Playwright session.

## 1. Required cookies

These three (or four) cookies must be present in the request, and they come from the logged-in browser session.

| Cookie | Purpose | Example value |
|---|---|---|
| `li_at` | Session token — the actual auth credential | `AQEDA...` (long random string) |
| `JSESSIONID` | Source of the csrf-token — looks like `"ajax:1234567890123456789"` | `ajax:1234567890123456789` |
| `lidc` | Routing hint | short string |
| `bcookie` | Browser fingerprint | short string |

Source: `nsandman/linkedin-api/linkedin_api/client.py` and `mguttmann/linkedin-internal-api/lib/vgreq.py`.

**Where to get them:**
- `storage_state.json` (Playwright's session format) — at the project root, already exists.
- `cookies.json` (raw linkedin cookies) — at the project root, already exists.
- Or via `page.context.cookies()` in Playwright.

**`li_at` and `JSESSIONID` are credentials. Never include them in any output file. The redaction layer in `redact.py` strips them.**

## 2. csrf-token derivation

The `csrf-token` header is derived from `JSESSIONID`:

```
csrf-token: <JSESSIONID with surrounding " stripped, "ajax:" prefix kept>
```

Algorithm (from `nsandman/linkedin_api/client.py`):

```python
def _csrf(self):
    cookie = next(c["value"] for c in self.cookies if c["name"] == "JSESSIONID")
    if cookie.startswith('"') and cookie.endswith('"'):
        cookie = cookie[1:-1]
    return cookie
```

So for `JSESSIONID = "ajax:1234567890123456789"`, the header is:

```
csrf-token: ajax:1234567890123456789
```

(Matching the `csrf-token` value the page itself sets in its HTML / cookie.) If the page is in an authenticated state, the JSESSIONID in the browser will already be in the `ajax:…` form, and the redaction is a no-op.

The csrf-token can rotate mid-session. If a request returns 403, re-read the cookie and retry.

## 3. Required request headers (Voyager REST + GraphQL)

For every Voyager REST.li / GraphQL call, the following headers must be set:

```
csrf-token:                <JSESSIONID minus surrounding ">
x-restli-protocol-version: 2.0.0
accept:                    application/vnd.linkedin.normalized+json+2.1
x-li-lang:                 en_US
x-li-track:                {"clientVersion":"1.13.xxxx","mpName":"voyager-web",...}
x-li-page-instance:        urn:li:page:d_flagship3_profile_view_base;<trackingId>
x-li-page-instance-tracking-id: <base64>
user-agent:                Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/... Safari/537.36
cookie:                    li_at=...; JSESSIONID="ajax:..."; lidc=...; bcookie=...
referer:                   https://www.linkedin.com/in/<vanity>/
origin:                    https://www.linkedin.com
```

**Note on `x-li-page-instance`:** this changes per page-type:

| Page | `x-li-page-instance` value |
|---|---|
| Main profile | `urn:li:page:d_flagship3_profile_view_base;<trackingId>` |
| Detail page | `urn:li:page:d_flagship3_detail_base;<trackingId>` |
| Activity composite | `urn:li:page:d_flagship3_profile_recent_activity_base;<trackingId>` |
| Overlay | `urn:li:page:d_flagship3_profile_overlay_base;<trackingId>` |

The `trackingId` is a per-page-load random ID. To get both `x-li-page-instance` and `x-li-page-instance-tracking-id` for the current page, evaluate in Playwright:

```python
info = page.evaluate("""() => {
  const meta = document.querySelector('meta[name="page-instance"]');
  return {
    pageInstance: meta ? meta.getAttribute('content') : null,
  };
}""")
```

The `trackingId` is usually found at `window.__INITIAL_STATE__` or in a `<script>` tag near the page-instance meta.

## 4. Required request headers (SDUI components)

For SDUI component calls (`POST /flagship-web/rsc-action/actions/component`):

```
content-type:              application/json
accept:                    application/json
x-li-rsc-stream:           true
x-li-application-version:  0.2.xxxx
x-li-page-instance:        urn:li:page:d_flagship3_<page>;<trackingId>
x-li-page-instance-tracking-id: <base64>
x-li-anchor-page-key:      d_flagship3_<page>
x-li-pageforestid:         <id>
x-li-application-instance: <base64>
x-li-track:                {"clientVersion":"0.2.xxxx","mpName":"web",...}  (note: mpName="web", NOT "voyager-web")
csrf-token:                <as above>
cookie:                    li_at=...; JSESSIONID="ajax:..."
referer:                   https://www.linkedin.com/in/<vanity>/
origin:                    https://www.linkedin.com
```

The SDUI `clientVersion` (e.g. `0.2.7335`) and `mpName: "web"` differ from Voyager's `clientVersion: 1.13.xxxx` / `mpName: "voyager-web"`. Source: `mguttmann/linkedin-internal-api/docs/03-SDUI-API.md`.

## 5. Reading the headers from a live Playwright page

The `introspect.py` script hooks `page.on("request")` and logs every request's headers + URL. This is the canonical way to harvest the exact header set the browser itself uses, then mirror it in our calls.

## 6. Redaction policy

`redact.py` strips the following from any captured data before writing to disk:

- `Cookie` request header
- `cookie` request header (lowercase variant)
- `authorization` request/response header
- `csrf-token` request header
- `x-li-page-instance-tracking-id` request/response header (full)
- `x-li-page-instance` request header (the `trackingId` suffix is stripped but the prefix `urn:li:page:d_flagship3_*` is kept for structural analysis)
- `x-li-pageforestid`, `x-li-anchor-page-key`, `x-li-application-instance` (structural prefix kept, tracking suffix stripped)
- `set-cookie` response header (would contain `li_at` / `JSESSIONID` rotation)
- All `li_at`, `JSESSIONID`, `csrf-token`, `access_token`, `id_token` values found anywhere in body JSON (defense in depth)

After redaction, the headers preserved are:

```
user-agent
accept
accept-encoding
accept-language
content-type
referer
origin
x-restli-protocol-version
x-li-lang
x-li-track
x-li-rsc-stream
x-li-application-version
x-li-anchor-page-key
x-li-pageforestid
x-li-page-instance (prefix only)
```

Plus the full request body, full response body, and all non-auth headers. This is enough to do structural analysis of the response without exposing live session material.

## 7. Reading cookies from the existing `storage_state.json`

```python
import json
from pathlib import Path

state = json.loads(Path("storage_state.json").read_text())
cookies = state.get("cookies", [])
by_name = {c["name"]: c["value"] for c in cookies}
li_at = by_name.get("li_at")
jsession = by_name.get("JSESSIONID")
# csrf_token = jsession.strip('"')
```

The existing `engine/scraper/browser.py` already does this internally. Our scripts can either:
- (A) call into `engine.scraper.browser.BrowserManager` and reuse the loaded page/context, or
- (B) re-parse `storage_state.json` directly for the introspector (no engine dependency).

Both approaches are supported.

## 8. Cloudflare note (2026)

`devag7/linkedin-mcp` documents that as of 2026, plain HTTP Voyager calls made outside a real browser context may be rejected by Cloudflare. Calling from inside Playwright (where the request is actually made by the browser using its cookies and TLS fingerprint) avoids the worst of this. All our capture scripts use Playwright's `context.request` API, which routes through the same TLS stack and cookie store as a regular page navigation.

If you still see 403s:
- Rotate the `li_at` cookie (the session token is the most likely culprit)
- Wait a few minutes — rate limit may be tripped
- Try with `headless=False` first to confirm the session is still valid in a real browser
