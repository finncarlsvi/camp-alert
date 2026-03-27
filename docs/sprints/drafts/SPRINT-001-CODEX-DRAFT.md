# SPRINT-001 Codex Draft: Camping Weekend Availability Monitor

## Overview

This sprint delivers the first working version of a continuously running camping
availability monitor for Santa Clara County Parks reservations on
`gooutsideandplay.org`. The system checks for user-selected Friday-through-
Sunday overnight campsite availability, filters out ADA-designated inventory,
respects user blackout weekends, routes requests through NordVPN, and sends a
WhatsApp notification when a qualifying weekend becomes available.

The implementation should favor a robust HTTP-first approach over brittle
browser automation. The first objective is to identify the site's underlying
reservation flow and any JSON/XHR endpoints used by the availability calendar.
If stable machine-readable endpoints are available, those become the primary
integration path. HTML parsing should exist only as a fallback when direct
availability endpoints are unavailable or incomplete.

Recommended implementation stack:

- Language: Python 3.12+
- HTTP + parsing: `httpx`, `selectolax` or `beautifulsoup4`
- Data models: `pydantic`
- Scheduling: in-process async polling loop for v1, with cron/systemd support
- Notifications: Twilio WhatsApp API
- Logging: standard `logging` with JSON-friendly structured fields
- Tests: `pytest`, `respx` or `pytest-httpx`, and fixture-based parser tests

The sprint should produce a service that can be run locally or on a small VPS,
configured entirely by a single JSON file plus environment variables for secret
credentials.

## Use Cases

1. A user wants to monitor one or more named campsites at overnight campgrounds
   and receive a WhatsApp alert as soon as a full Friday-Saturday-Sunday stay is
   possible.
2. A user wants to exclude weekends they cannot travel, such as weddings or
   holidays, using a JSON config instead of editing code.
3. A user wants the system to ignore ADA inventory and non-overnight facilities
   such as day-use picnic areas or reservable shelters.
4. A user wants requests to originate over NordVPN so the monitor can operate
   from a stable, privacy-preserving network path and recover from temporary IP-
   based throttling.
5. A user wants duplicate alerts suppressed so the same weekend and campsite do
   not generate repeated WhatsApp messages on every poll cycle.
6. A user wants the system to continue running unattended, recover from transient
   failures, and record enough detail in logs to troubleshoot parsing or
   reservation-site changes.

## Architecture

The initial architecture should be organized as a small service with clear
boundaries between configuration, availability retrieval, filtering, alerting,
and runtime orchestration.

### Core Components

- `ConfigLoader`
  - Loads and validates the JSON config file.
  - Expands monitoring rules into concrete date windows.
  - Validates campsite selectors, date formats, blackout ranges, and polling
    settings.

- `WeekendPlanner`
  - Generates upcoming Friday-start weekend windows for the configured booking
    horizon.
  - Removes windows overlapping any blackout rules.
  - Produces canonical records such as `2026-05-15 -> 2026-05-17`.

- `NordVpnController`
  - Verifies that NordVPN is installed and connected before polling begins.
  - Supports one of two modes:
    - `system_cli`: use the local `nordvpn` CLI to connect/reconnect.
    - `proxy`: route HTTP requests through a configured NordVPN proxy endpoint.
  - Exposes health checks and reconnect behavior for network failures or HTTP
    blocks.

- `ReservationClient`
  - Maintains an HTTP session with cookies, headers, retry rules, and rate
    limiting.
  - Discovers or calls the reservation site's search endpoints.
  - Normalizes raw responses into structured campground/site availability data.

- `CampgroundCatalog`
  - Maps user-friendly site identifiers to the site's internal facility or unit
    identifiers.
  - Persists discovered metadata such as campground name, site name, site type,
    ADA flags, and overnight/day-use classification.
  - Allows a bootstrap command to refresh catalog data when the site changes.

- `AvailabilityFilter`
  - Applies the domain rules:
    - overnight only
    - non-ADA only
    - Friday check-in through Sunday checkout only
    - user allowlist of parks or campsites
    - blackout weekend exclusion
  - Produces candidate matches for notification.

- `StateStore`
  - Saves previously alerted matches, recent run metadata, and optional facility
    catalog snapshots.
  - For v1, a local JSON or SQLite file is sufficient.
  - Prevents duplicate WhatsApp messages for unchanged availability.

- `WhatsAppNotifier`
  - Formats user-friendly alerts.
  - Sends messages through Twilio's WhatsApp endpoint.
  - Implements retry, response logging, and idempotency based on alert keys.

- `PollingService`
  - Runs the periodic check loop.
  - Handles startup validation, VPN health verification, polling cadence,
    backoff, and graceful shutdown.

### Proposed Runtime Flow

1. Load config and secrets.
2. Validate NordVPN mode and ensure outbound connectivity.
3. Load cached campground/site catalog or bootstrap it from the site.
4. Generate target weekends.
5. For each configured campsite or campground rule, query availability data for
   the relevant weekends.
6. Normalize and filter the results.
7. Compare matches against prior sent-alert state.
8. Send WhatsApp notifications for newly discovered openings.
9. Persist state and sleep until the next poll interval.

### Scraping / Query Strategy for `gooutsideandplay.org`

The most important technical task in this sprint is determining how the site
represents inventory and availability.

Primary approach:

- Use browser devtools manually during implementation to inspect the reservation
  search flow for Santa Clara County campgrounds.
- Identify:
  - initial facility search requests
  - campsite detail requests
  - availability calendar requests
  - any hidden form fields or anti-CSRF tokens
  - cookies required to maintain a valid session
- Prefer calling JSON, XML, or structured XHR endpoints directly. These are more
  stable and easier to test than parsing rendered pages.

Fallback approach:

- If the site only exposes HTML search results, implement parsers for the
  smallest stable fragments possible.
- Anchor parsing on semantic labels, form names, and internal IDs instead of CSS
  classes likely to drift.
- Snapshot representative HTML fixtures for parser tests.

Normalization strategy:

- Convert site-specific terminology into internal models:
  - `park_name`
  - `campground_name`
  - `site_name`
  - `site_id`
  - `site_type`
  - `is_ada`
  - `is_overnight`
  - `available_dates`
  - `minimum_stay`
- Mark each result with its source confidence:
  - `api_confirmed`
  - `html_parsed`
  - `catalog_inferred`

Specific filtering for overnight and ADA inventory:

- Prefer explicit platform metadata when available, such as facility type or
  accessibility attributes.
- If the site does not expose a clean ADA flag, apply a layered rule set:
  1. explicit accessibility field
  2. site name containing ADA markers
  3. facility description keywords such as `accessible` or `ADA`
- The filter should be conservative: if a site cannot be confidently classified
  as non-ADA overnight inventory, exclude it until catalog data is reviewed.

Weekend availability logic:

- A match requires uninterrupted availability for:
  - Friday night
  - Saturday night
  - Sunday checkout
- Internally treat this as `check_in = Friday`, `nights = 2` unless the site
  model requires explicit occupancy through a Sunday date boundary. The exact
  stay semantics must be confirmed during endpoint inspection.
- Support minimum-stay rules; for example, if a site requires three nights and a
  Friday-Sunday plan is not reservable, it should not alert.

### NordVPN Integration Strategy

NordVPN should be treated as a transport dependency, not embedded into the core
availability logic. The poller should work with or without VPN, but the runtime
must be able to enforce VPN connectivity when configured.

Two supported modes:

- `system_cli` (recommended for a single host)
  - Shell out to `nordvpn status`, `nordvpn connect`, and optionally
    `nordvpn disconnect`.
  - Verify connectivity before each poll cycle or after network failures.
  - Record active country/city/server in logs.
  - On repeated 403/429 responses, trigger reconnect with jitter and retry.

- `proxy`
  - Use NordVPN proxy credentials with `httpx` proxy support if the paid plan
    and host environment expose a suitable endpoint.
  - This mode avoids shelling out but depends on reliable proxy credentials and
    host support.

Connection policy:

- Start with a single stable geography near the target service rather than
  rotating aggressively.
- Rotate only on evidence of blocking, repeated transport errors, or explicit
  operator request.
- Respect modest polling intervals to reduce the need for reconnects.

Failure handling:

- Distinguish between:
  - VPN unavailable
  - internet unavailable
  - reservation site unavailable
  - reservation site rate limiting
- Retry with bounded exponential backoff.
- Do not spam WhatsApp on infrastructure failures; log locally instead.

### WhatsApp Notification Strategy

Twilio WhatsApp is the most practical v1 integration because it offers a stable
API, simple credentials, and a straightforward Python SDK or REST interface.

Notification design:

- Send one message per newly available weekend/site combination.
- Message should include:
  - campground name
  - site name
  - weekend dates
  - booking URL or relevant reservation page
  - detection timestamp
- Optionally include the poll source and whether the result came from direct API
  data or HTML parsing.

Deduplication key:

- `park + campground + site + check_in + check_out`

Re-alert behavior:

- Default: only alert once per unique opening until availability disappears and
  later reappears.
- The state store should track `first_seen_at`, `last_seen_at`, `alerted_at`,
  and `status`.

Error handling:

- If Twilio rejects a message, record the provider response and retry according
  to a short bounded policy.
- Provider secrets must never live in the JSON config; use environment variables.

## Implementation (phased)

### Phase 1: Discovery and Technical Spike

Goals:

- Identify the reservation platform and the exact availability request flow.
- Capture sample responses for campgrounds and campsite inventory.
- Confirm how Friday-Sunday stays are represented by the site.
- Confirm how ADA and overnight inventory can be differentiated.

Deliverables:

- A short reverse-engineering note under `docs/`.
- Saved sanitized fixtures for parser and client tests.
- A decision on `ReservationClient` primary mode: endpoint-driven or HTML-first.

Exit criteria:

- At least one campground can be queried repeatably from code for a known date
  range.

### Phase 2: Core Data Models and Config Loader

Goals:

- Build validated internal models for config, weekends, campsite selectors,
  catalog entries, availability records, and alert state.
- Define the JSON schema and enforce strong validation on startup.

Deliverables:

- `ConfigLoader`
- `WeekendPlanner`
- JSON config example and schema documentation
- Unit tests for blackout and weekend generation logic

Exit criteria:

- Invalid config fails fast with actionable errors.
- Target weekend generation matches expected date fixtures.

### Phase 3: Reservation Client and Catalog Bootstrap

Goals:

- Implement the HTTP session layer.
- Build campground/site discovery and metadata normalization.
- Persist a local catalog for mapping config selectors to site IDs.

Deliverables:

- `ReservationClient`
- `CampgroundCatalog`
- Bootstrap command such as `python -m app.bootstrap_catalog`
- Parser and client tests based on saved fixtures

Exit criteria:

- The service can resolve configured campsite selectors to internal site records.

### Phase 4: Filtering, Matching, and State Management

Goals:

- Implement availability normalization and domain filters.
- Add deduplicated state tracking for alerts.
- Enforce overnight-only and non-ADA-only policies.

Deliverables:

- `AvailabilityFilter`
- `StateStore`
- Unit tests for filtering and duplicate suppression

Exit criteria:

- A known available fixture produces exactly the expected match set.

### Phase 5: NordVPN and Notification Integrations

Goals:

- Add NordVPN runtime validation and reconnect logic.
- Add Twilio WhatsApp notification delivery.
- Ensure secrets are injected via environment variables.

Deliverables:

- `NordVpnController`
- `WhatsAppNotifier`
- Integration tests with mocked provider responses

Exit criteria:

- A simulated new opening causes one successful WhatsApp send.

### Phase 6: Polling Service and Operational Hardening

Goals:

- Build the main continuous poll loop.
- Add structured logs, backoff, and graceful shutdown.
- Support systemd or cron-driven execution patterns.

Deliverables:

- `PollingService`
- CLI entrypoint such as `python -m app.run`
- Example service unit or cron documentation

Exit criteria:

- The service can run unattended across multiple poll cycles without duplicate
  alerts or unhandled exceptions.

## Files Summary

This sprint should create a small but intentional project layout.

- `README.md`
  - Setup, configuration, environment variables, and run instructions.
- `docs/reverse-engineering/gooutsideandplay-notes.md`
  - Captured endpoint and page flow findings.
- `docs/sprints/drafts/SPRINT-001-CODEX-DRAFT.md`
  - This sprint draft.
- `config/example.config.json`
  - User-editable example configuration.
- `src/app/config.py`
  - Pydantic config models and loader.
- `src/app/weekends.py`
  - Friday-Sunday generation and blackout filtering.
- `src/app/catalog.py`
  - Campground/site metadata models and lookup logic.
- `src/app/client.py`
  - Reservation-site HTTP client and parsers.
- `src/app/filtering.py`
  - ADA, overnight, and user-scope filtering.
- `src/app/state.py`
  - Persistent deduplication state.
- `src/app/vpn.py`
  - NordVPN integration and connectivity checks.
- `src/app/notify.py`
  - Twilio WhatsApp integration.
- `src/app/service.py`
  - Polling orchestration.
- `tests/`
  - Unit and fixture-based integration tests.

### JSON Config Format

The JSON file should be the single non-secret control plane for the app.

Recommended structure:

```json
{
  "polling": {
    "interval_minutes": 30,
    "booking_horizon_weeks": 20,
    "request_timeout_seconds": 20,
    "max_retries": 3
  },
  "vpn": {
    "enabled": true,
    "mode": "system_cli",
    "connect_on_start": true,
    "reconnect_on_http_statuses": [403, 429],
    "country": "United States",
    "city": "San Jose"
  },
  "notifications": {
    "provider": "twilio_whatsapp",
    "to": "whatsapp:+15551234567",
    "dedupe_realert_after_hours": 0
  },
  "search": {
    "counties": ["Santa Clara"],
    "parks": [
      "Coyote Lake Harvey Bear Ranch County Park",
      "Mt. Madonna County Park",
      "Uvas Canyon County Park",
      "Sanborn County Park",
      "Joseph D. Grant County Park"
    ],
    "campsites": [
      {
        "park": "Mt. Madonna County Park",
        "campground": "Lower Loop",
        "sites": ["12", "14", "18"]
      },
      {
        "park": "Uvas Canyon County Park",
        "sites": ["Black Rock 3", "Black Rock 5"]
      }
    ],
    "exclude_ada": true,
    "overnight_only": true,
    "weekend_pattern": {
      "check_in_weekday": "friday",
      "checkout_weekday": "sunday"
    }
  },
  "blackout_dates": {
    "weekends": [
      {"start": "2026-05-22", "end": "2026-05-24", "reason": "Memorial Day trip"},
      {"start": "2026-07-03", "end": "2026-07-05", "reason": "Family event"}
    ],
    "ranges": [
      {"start": "2026-08-01", "end": "2026-08-31", "reason": "Out of town"}
    ]
  }
}
```

Config rules:

- Secrets are excluded from JSON. The following should be environment variables:
  - `TWILIO_ACCOUNT_SID`
  - `TWILIO_AUTH_TOKEN`
  - `TWILIO_WHATSAPP_FROM`
  - optional NordVPN credentials if proxy mode is used
- `parks` provides a broad scope; `campsites` narrows to explicit targets.
- Each `campsites` entry should support either exact site names or normalized
  site numbers once the catalog is known.
- `blackout_dates.weekends` is for exact Friday-Sunday exclusions.
- `blackout_dates.ranges` blocks any candidate weekend that overlaps the range.
- `booking_horizon_weeks` controls how far ahead the system searches.
- Future schema versions should include a top-level `version` field.

## Definition of Done

This sprint is complete when all of the following are true:

- A validated JSON config drives the application without code changes.
- The system can query `gooutsideandplay.org` and resolve at least one real
  Santa Clara County campground availability flow.
- Friday-Sunday weekend windows are generated correctly and blackout rules are
  enforced.
- ADA-designated and non-overnight inventory are excluded from alerting.
- The app can run through NordVPN in at least one supported mode.
- A newly detected opening triggers exactly one WhatsApp notification.
- The app records state to avoid duplicate alerts across poll cycles.
- Core date logic, filtering, client parsing, and notification behavior are
  covered by tests.
- Setup and runtime instructions are documented in `README.md`.

## Risks

- The target site may not expose stable structured endpoints, increasing parser
  fragility.
- Anti-bot controls, session expiry, or dynamic tokens may complicate the HTTP
  client.
- The semantics of a Friday-Sunday stay may differ from a simple two-night query
  on the reservation platform.
- ADA or overnight classification may be inconsistently labeled across parks.
- NordVPN CLI behavior may vary by host OS and account setup.
- Twilio WhatsApp may require sender approval or sandbox setup before production
  delivery works.

## Security

- Keep all provider secrets out of the JSON config and repository.
- Use environment variables or a local `.env` file excluded from version control.
- Redact cookies, tokens, phone numbers, and provider responses in logs.
- Avoid storing full HTML responses containing account-specific or session data
  unless sanitized.
- Apply conservative polling intervals and bounded retries to reduce the chance
  of being flagged for abusive traffic.
- Document that the operator is responsible for ensuring use of the reservation
  site is compliant with its terms of service.

## Dependencies

- Python 3.12+
- NordVPN client or supported proxy access
- Twilio account with WhatsApp capability
- Access to `gooutsideandplay.org` from the runtime environment
- Python packages:
  - `httpx`
  - `pydantic`
  - `pytest`
  - `beautifulsoup4` or `selectolax`
  - `tenacity` or equivalent retry helper
  - `twilio`

## Open Questions

1. What exact reservation engine powers `gooutsideandplay.org`, and can its
   availability data be queried without full browser automation?
2. Does the site model a weekend opening as a two-night reservation with Sunday
   checkout, or is there a different availability boundary to respect?
3. Are ADA campsites mixed into the same inventory with explicit metadata, or
   will a human-reviewed site catalog be needed?
4. Are there park-specific rules, such as minimum stays or booking windows, that
   should be encoded per campground?
5. Is NordVPN CLI available on the intended runtime host, or should proxy mode
   be the default transport strategy?
6. Should the v1 service run continuously in-process, or should it execute as a
   periodic one-shot job under cron/systemd?
7. Should alerts include a direct booking deep link, and can that link be made
   stable enough to be useful?
8. Should duplicate re-alerting be allowed after a configurable cooldown, or
   only after availability is observed to disappear and return?
