# SPRINT-001 Intent: Camping Spot Availability Checker

## Seed Prompt

Create a program that uses API to my paid NordVPN to continuously check free
weekends for camping spots on gooutsideandplay.org for Santa Clara County Parks.
There should be a JSON file where I can specify weekends that I can't go as well
as what campsites I want. Make sure to not look at ADA sites, and only overnight
campgrounds. When a free Friday-Sunday spot is found, send me a WhatsApp message.

## Orientation Summary

- **Greenfield project** — empty repo, no existing code or conventions
- **Target site**: gooutsideandplay.org — Santa Clara County Parks reservation
  portal. No documented public API; will require HTTP-level inspection (scraping
  or reverse-engineering AJAX endpoints) to query availability.
- **Overnight campgrounds** in the system include: Coyote Lake Harvey Bear,
  Mt. Madonna, Uvas Canyon, Sanborn-Skyline, Joseph Grant, and potentially others.
- **Key integrations**: NordVPN (rotate IP / avoid rate-limiting), WhatsApp
  messaging (Twilio or similar), periodic scheduling (cron / daemon loop).
- **Constraints**: Exclude ADA-accessible-only sites. Only check overnight
  camping (not day-use picnic areas). Only look at Friday-Sunday windows.

## Relevant Codebase Areas

N/A — greenfield project. Language/framework TBD (Python likely best fit for
scraping + scheduling + API integrations).

## Constraints & Patterns

- Must respect gooutsideandplay.org terms of service / rate limits
- NordVPN integration to rotate IPs and avoid being blocked
- Config-driven: user specifies blackout weekends and desired campsites in JSON
- Must filter out ADA-designated sites from results
- Only overnight campground facilities (not day-use, not group picnic)
- Weekend = Friday night through Sunday (Fri-Sat-Sun availability)
- Notification via WhatsApp when availability found

## Success Criteria

1. Program can scrape/query gooutsideandplay.org for camping availability
2. Correctly identifies overnight-only campgrounds (excludes day-use, ADA)
3. Checks only user-specified campsites and skips blackout weekends
4. Routes traffic through NordVPN
5. Sends WhatsApp notification when a free Fri-Sun weekend slot is found
6. Runs continuously (scheduled polling) without manual intervention
7. Configuration is entirely via a single JSON file

## Verification Strategy

- Unit tests for date logic (weekend calculation, blackout filtering)
- Integration test against live site (with VPN) to validate scraping works
- Mock-based tests for WhatsApp notification pipeline
- Manual end-to-end test: configure a known-available weekend → verify WhatsApp msg

## Uncertainty Assessment

| Factor | Level | Reason |
|--------|-------|--------|
| **Correctness** | High | No public API; must reverse-engineer site. Site structure may change. |
| **Scope** | Medium | Core loop is clear but NordVPN + WhatsApp integrations add surface area. |
| **Architecture** | Medium | Greenfield, but standard scraping-daemon pattern. Integration choices (Twilio vs WhatsApp Business API, NordVPN CLI vs API) need decisions. |

## Open Questions

1. What is the underlying reservation platform (ActiveNetwork, etc.) and does it
   expose any JSON/AJAX endpoints we can call directly instead of HTML scraping?
2. Which WhatsApp delivery method — Twilio API, WhatsApp Business API, or
   something like whatsapp-web.js?
3. NordVPN integration — CLI (`nordvpn connect`) or SOCKS5/HTTP proxy via
   NordVPN credentials?
4. How frequently should availability be checked (every 15 min? hourly? daily?)?
5. Should the program notify once per newly-found opening, or re-notify?
6. What specific campsites does the user want to monitor initially?
