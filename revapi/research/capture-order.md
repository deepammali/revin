# Capture Order

The 12 detail routes plus the bonus captures, in a recommended order that balances confidence and risk.

## Why this order

- **Step 1–2**: warm up the session and confirm the capture pipeline works.
- **Step 3–7**: the most-documented Voyager REST endpoints — these confirm the pipeline produces useful output and validate the predicted response shapes.
- **Step 8–10**: in-profile Part components (already verified in your existing capture, but we re-capture to have a controlled reference).
- **Step 11**: activity composite, the richest single source.
- **Step 12**: contact info overlay.
- **Step 13–14**: probes (not captures) — they don't fail loudly, just record what comes back.

## Order

| # | Route / source | Why this position |
|---|---|---|
| 1 | Session warmup: visit `/in/<v>/` | Confirms cookies still work; flushes csrf-token; yields GlobalNav response for free |
| 2 | Session warmup: visit `/in/<v>/recent-activity/` | Captures the activity composite with comments loader |
| 3 | `/in/<v>/details/skills/` | Most-documented REST endpoint; smallest risk |
| 4 | `/in/<v>/details/experience/` | Well-documented REST; `positionGroups` decorationId is the best-tested path |
| 5 | `/in/<v>/details/education/` | Same Part-1 component as the main profile; easy cross-check |
| 6 | `/in/<v>/details/recommendations/` | Documented REST; verifies pagination/cursor |
| 7 | `/in/<v>/details/about/` | GraphQL `ProfileSummary` — likely requires live-captured hash |
| 8 | `/in/<v>/details/certifications/` | Part 1 already covered; detail page may be a different surface |
| 9 | `/in/<v>/details/projects/` | Strong ServerRequest evidence from Part 1 |
| 10 | `/in/<v>/details/volunteer-experience/` | Part 1 already covered |
| 11 | `/in/<v>/details/honors/` | Predicted Part 2; uncertain; capture to find out |
| 12 | `/in/<v>/details/languages/` | Predicted Part 2; uncertain; capture to find out |
| 13 | `/in/<v>/details/featured/` | Newer surface, most uncertain; SDUI prediction |
| 14 | `/in/<v>/details/activities/recent/` | GraphQL `voyagerFeedDashProfileUpdates` — verified hash |
| 15 | `/in/<v>/overlay/contact-info/` | Well-documented REST; quick win |
| 16 | Probe: Part 2 components | Side-quest to find Skills/Honors/... without a detail page |
| 17 | Probe: Part 3 components | Side-quest to find About/Featured |
| 18 | Probe: Part 4 components | Side-quest |
| 19 | Probe: Part 6 components | Side-quest |

Steps 1–15 are the detail-route captures. Steps 16–19 are component probes that try multiple `componentId`s against the SDUI component endpoint to find which ones return data.

## What "success" looks like per step

A capture is successful if:
- Status 200
- Response is `application/vnd.linkedin.normalized+json+2.1` (Voyager) or `application/json` (SDUI)
- Response body parses as JSON
- At least one of the predicted candidate endpoints is hit

A capture is partial if:
- 200 with non-JSON body (HTML scaffold around an empty data block — common for some detail pages)
- 200 with `data.errors[]` populated (GraphQL failure)
- 403 (auth — wait and retry, or refresh `li_at`)
- 404 (endpoint truly gone — fall through to next prediction)

A capture is a fail if:
- 503 / network error
- Body can't be redacted safely (e.g. set-cookie header indicates mid-capture rotation)

## Rate limiting

LinkedIn throttles aggressively. Between detail-page navigations:
- Wait 2–3 seconds minimum
- If 429 / challenge page, back off 60s
- Don't loop tightly across the 12 routes — let `run_captures.py` pace them with `time.sleep(3)` between routes

## Per-vanity iterations

Run all 15 detail routes against `deepammali` first (smaller profile, less data = faster, less likely to trigger rate limit), then against `shellybiswas` (more data, stress-tests the parser paths).

After both are captured, run steps 16–19 (probes) once per vanity.

## Output file naming

```
revapi/captures/<vanity>/details-<route>.json
revapi/captures/<vanity>/part-probe-<componentId>.json
```

Example:

```
revapi/captures/deepammali/details-skills.json
revapi/captures/deepammali/details-experience.json
revapi/captures/deepammali/details-education.json
revapi/captures/deepammali/details-recommendations.json
revapi/captures/deepammali/details-about.json
revapi/captures/deepammali/details-certifications.json
revapi/captures/deepammali/details-projects.json
revapi/captures/deepammali/details-volunteer.json
revapi/captures/deepammali/details-honors.json
revapi/captures/deepammali/details-languages.json
revapi/captures/deepammali/details-featured.json
revapi/captures/deepammali/details-activities-recent.json
revapi/captures/deepammali/overlay-contact-info.json
revapi/captures/deepammali/session-warmup-profile.json
revapi/captures/deepammali/session-warmup-recent-activity.json
revapi/captures/deepammali/part-probe-profileCardsBelowActivityPart2.json
revapi/captures/deepammali/part-probe-profileCardsBelowActivityPart3.json
revapi/captures/deepammali/part-probe-profileCardsBelowActivityPart4.json
revapi/captures/deepammali/part-probe-profileCardsBelowActivityPart6.json
revapi/captures/deepammali/part-probe-profileCardsAboveActivity.json
revapi/captures/deepammali/part-probe-profileCardsBelowActivityPart1WithExp.json
```

Total per vanity: 12 detail routes + 1 overlay + 2 warmup + 6 part-probes = **21 files**.

For 2 vanities: 42 files. With 2–3s pacing + auth check, expect ~3–4 minutes per vanity = **~8 minutes total** to capture everything.

## Reading the captures

Each capture JSON has this shape:

```json
{
  "meta": {
    "vanity": "deepammali",
    "route": "details-skills",
    "captured_at": "2026-08-29T...",
    "matched_prediction": 1,
    "matched_endpoint": "GET /voyager/api/identity/profiles/deepammali/skills?count=100&start=0",
    "outcome": "ok | partial | fail",
    "duration_ms": 1245
  },
  "request": {
    "method": "GET",
    "url": "https://www.linkedin.com/voyager/api/identity/profiles/deepammali/skills?count=100&start=0",
    "headers": { ... redacted ... },
    "post_data": null
  },
  "response": {
    "status": 200,
    "content_type": "application/vnd.linkedin.normalized+json+2.1",
    "headers": { ... redacted ... },
    "body": { ... full parsed JSON ... }
  }
}
```

To build the empirical layer of `field-to-endpoint-map.md`, you:
1. Open the capture
2. Diff `response.body` against the predicted response shape in `predicted-endpoints.md`
3. If matched, mark the prediction as **confirmed** in `field-to-endpoint-map.md`
4. If not matched, look at `request.url` and update the map to the **actual** endpoint
