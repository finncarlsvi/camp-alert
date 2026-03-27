# SPRINT-001: Camping Spot Availability Monitor

## Overview

Build a continuously running Python service that monitors gooutsideandplay.org
(Santa Clara County Parks) for weekend camping availability. The system queries
the Camava5 reservation platform's AJAX endpoint, filters results (overnight
only, non-ADA, user-specified parks/sites), and sends WhatsApp notifications
via Twilio when a free Friday-Sunday slot is found. Requests route through
NordVPN SOCKS5 proxy to avoid rate limiting.

## Resolved Open Questions (from Research)

1. **Platform**: Camava5 by Art Street Interactive (Classic ASP). No public API.
2. **Weekend stay**: Friday check-in, 2 nights, Sunday check-out. arrive_date=Friday, res_length=2.
3. **ADA filtering**: Keyword "ada" in site description (case-insensitive).
4. **VPN approach**: NordVPN SOCKS5 proxy via httpx[socks] (not CLI, not Docker).
5. **Notification**: Twilio WhatsApp API.
6. **Architecture**: Standalone custom scraper (not camply provider).
7. **Primary endpoint**: POST /reservation/getresults.asp (AJAX, returns JSON).
8. **Fallback**: GET /Index.asp?actiontype=camping&park_idno={id}&arrive_date={date}&res_length={length} + HTML parsing.
9. **Anti-bot**: Minimal — no Cloudflare, no reCAPTCHA, no CSRF tokens.
10. **Duplicate alerts**: Alert once per unique opening until it disappears and reappears.

## Park IDs

| Park | ID | Types |
|------|----|-------|
| Coyote Lake Harvey Bear | 3 | Tent, RV (hookups) |
| Joseph D. Grant | 6 | Tent, RV (no hookups) |
| Mt. Madonna | 8 | Tent, RV, Yurts, Group, Horse |
| Sanborn | 9 | Hike-in Tent, RV (hookups) |
| Uvas Canyon | 12 | Tent, RV (no hookups) |

## Technical Stack

- Python 3.12+
- httpx + httpx[socks] (HTTP client with SOCKS5 proxy)
- pydantic (config validation + data models)
- beautifulsoup4 (HTML fallback parsing)
- twilio (WhatsApp notifications)
- tenacity (retry with backoff)
- pytest + respx (testing)
- python-dotenv (env var management)

## Project Layout

```
camping/
├── pyproject.toml
├── config/
│   └── example.config.json
├── src/
│   └── app/
│       ├── __init__.py
│       ├── config.py          # Pydantic config models and loader
│       ├── weekends.py        # Friday-Sunday generation, blackout filtering
│       ├── client.py          # HTTP client for gooutsideandplay.org
│       ├── parser.py          # Response parsing (JSON + HTML fallback)
│       ├── filtering.py       # ADA, overnight, user-scope filtering
│       ├── state.py           # SQLite-based deduplication state
│       ├── vpn.py             # NordVPN SOCKS5 proxy configuration
│       ├── notify.py          # Twilio WhatsApp notifications
│       └── service.py         # Polling orchestration + main loop
├── tests/
│   ├── __init__.py
│   ├── test_config.py
│   ├── test_weekends.py
│   ├── test_client.py
│   ├── test_parser.py
│   ├── test_filtering.py
│   ├── test_state.py
│   ├── test_notify.py
│   └── fixtures/              # Saved response fixtures
│       └── ...
└── .env.example
```

## Implementation Phases

### Phase 1: Project Setup + Config Loader

Create the project structure with pyproject.toml, install dependencies.
Implement Pydantic config models and loader.

**Config format** (`config/example.config.json`):
```json
{
  "polling": {
    "interval_minutes": 15,
    "booking_horizon_weeks": 20,
    "request_timeout_seconds": 20,
    "max_retries": 3
  },
  "vpn": {
    "enabled": true,
    "proxy_url": "socks5h://user:pass@host:1080"
  },
  "notifications": {
    "provider": "twilio_whatsapp",
    "to": "whatsapp:+15551234567"
  },
  "search": {
    "parks": [3, 6, 8, 9, 12],
    "exclude_ada": true,
    "overnight_only": true,
    "check_in_weekday": "friday",
    "nights": 2
  },
  "blackout_weekends": [
    {"start": "2026-05-22", "reason": "Memorial Day"},
    {"start": "2026-07-03", "reason": "Family event"}
  ]
}
```

Secrets via environment variables:
- `TWILIO_ACCOUNT_SID`
- `TWILIO_AUTH_TOKEN`
- `TWILIO_WHATSAPP_FROM`
- `NORDVPN_PROXY_URL` (overrides config vpn.proxy_url)

**Exit criteria**: Config loads and validates. Invalid config produces actionable errors.

### Phase 2: Weekend Planner

Implement `weekends.py`:
- Generate all upcoming Friday dates within booking_horizon_weeks
- Each weekend = (friday_date, friday_date + 2 days) for check-in/check-out
- Filter out weekends overlapping blackout dates/ranges
- Return list of Weekend(check_in, check_out, nights) objects

**Exit criteria**: Unit tests pass for weekend generation and blackout filtering.

### Phase 3: Reservation Client + Parser

Implement `client.py` and `parser.py`:

**Primary approach** — POST to AJAX endpoint:
```python
response = client.post(
    "https://gooutsideandplay.org/reservation/getresults.asp",
    data={
        "parent_idno": park_id,
        "arrive_date": "3/20/2026",
        "depart_date": "3/22/2026",
        "cust_type_idno": "",
        "isBuilder": "false",
        "typeUrl": "camping",
        "showsites": "true",
    }
)
```

**Fallback** — GET with HTML parsing:
```python
response = client.get(
    f"https://gooutsideandplay.org/Index.asp?actiontype=camping"
    f"&park_idno={park_id}&arrive_date={date}&res_length={nights}"
)
# Parse div#list_camping table rows
```

The parser should normalize results into:
```python
@dataclass
class CampsiteResult:
    park_id: int
    park_name: str
    site_name: str
    site_type: str  # tent, rv, yurt, group, hike-in
    is_ada: bool
    is_overnight: bool
    available: bool
    check_in: date
    check_out: date
```

Save sample responses as test fixtures in tests/fixtures/.

**Exit criteria**: Can query at least one park and get parsed availability results.

### Phase 4: Filtering + State Management

Implement `filtering.py`:
- Filter out ADA sites (site_name or description contains "ada", case-insensitive)
- Filter out non-overnight (exclude group picnic, day-use)
- Filter to user-specified parks only
- Filter to tent/RV/yurt types (exclude horse camps unless configured)

Implement `state.py`:
- SQLite database tracking seen availability
- Dedup key: park_id + site_name + check_in + check_out
- Track: first_seen_at, last_seen_at, alerted_at, status (new/alerted/gone)
- Only alert for status=new (not previously alerted for this combo)
- If availability disappears and reappears, reset to new

**Exit criteria**: Filtering tests pass. State store correctly deduplicates.

### Phase 5: VPN + Notifications

Implement `vpn.py`:
- Configure httpx.Client with SOCKS5 proxy from config/env
- Verify connectivity before polling (simple GET to check IP)
- Handle proxy connection failures gracefully

```python
import httpx

def create_client(config) -> httpx.Client:
    proxy_url = os.getenv("NORDVPN_PROXY_URL") or config.vpn.proxy_url
    return httpx.Client(
        proxy=proxy_url if config.vpn.enabled else None,
        timeout=config.polling.request_timeout_seconds,
        headers={"User-Agent": "Mozilla/5.0 ..."},
    )
```

Implement `notify.py`:
- Send WhatsApp via Twilio when new availability found
- Message includes: park name, site name, dates, booking URL
- Booking URL: `https://gooutsideandplay.org/Index.asp?actiontype=camping&park_idno={id}`

```python
from twilio.rest import Client

def send_alert(config, campsite: CampsiteResult):
    client = Client(os.getenv("TWILIO_ACCOUNT_SID"), os.getenv("TWILIO_AUTH_TOKEN"))
    body = (
        f"Campsite available!\n"
        f"Park: {campsite.park_name}\n"
        f"Site: {campsite.site_name}\n"
        f"Dates: {campsite.check_in} to {campsite.check_out}\n"
        f"Book: https://gooutsideandplay.org/Index.asp?actiontype=camping&park_idno={campsite.park_id}"
    )
    client.messages.create(
        from_=os.getenv("TWILIO_WHATSAPP_FROM"),
        to=config.notifications.to,
        body=body,
    )
```

**Exit criteria**: Mock-based tests pass for both VPN client creation and WhatsApp sending.

### Phase 6: Polling Service + CLI Entry Point

Implement `service.py`:
- Main polling loop that ties everything together
- Load config → create VPN client → generate weekends → for each park+weekend: query → parse → filter → check state → notify
- Structured logging (JSON-friendly)
- Graceful shutdown on SIGINT/SIGTERM
- Exponential backoff on errors (via tenacity)
- Sleep between poll cycles

CLI entry point: `python -m app.run`

```python
# src/app/__main__.py or src/app/run.py
if __name__ == "__main__":
    from app.service import run
    run()
```

**Exit criteria**: Service runs multiple poll cycles without crashes or duplicate alerts.

## JSON Config Format

See Phase 1 above for the config structure. Key rules:
- Secrets are NEVER in JSON config — always env vars or .env
- `parks` uses numeric IDs (3, 6, 8, 9, 12)
- `blackout_weekends` uses ISO date strings for the Friday start date
- `check_in_weekday` + `nights` define the stay pattern

## Definition of Done

- [ ] Validated JSON config drives the application without code changes
- [ ] System can query gooutsideandplay.org and parse campground availability
- [ ] Friday-Sunday weekend windows generated correctly with blackout filtering
- [ ] ADA-designated and non-overnight inventory excluded from alerting
- [ ] App routes requests through NordVPN SOCKS5 proxy when configured
- [ ] Newly detected opening triggers exactly one WhatsApp notification
- [ ] State store prevents duplicate alerts across poll cycles
- [ ] Core date logic, filtering, client parsing, and notification covered by tests
- [ ] All tests pass
- [ ] .env.example documents required environment variables

## Security

- All secrets via environment variables, never in config or repo
- .env in .gitignore
- Redact phone numbers and tokens in logs
- Conservative polling interval (15+ minutes)
- Bounded retries with backoff
