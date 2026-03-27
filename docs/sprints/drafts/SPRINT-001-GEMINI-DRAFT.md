# SPRINT-001 Gemini Draft: Camping Spot Availability Checker

## Overview

The goal of this sprint is to create a continuous polling daemon that monitors gooutsideandplay.org (Santa Clara County Parks) for weekend camping availability. The program will specifically target overnight campgrounds for user-specified locations, filtering out ADA-designated sites and day-use areas. It will respect a JSON configuration file specifying desired campsites and blackout weekends. To prevent rate-limiting and IP bans, the system will utilize a NordVPN integration to rotate IP addresses. Upon finding a matching available spot for a Friday-Sunday window, the program will send an automated WhatsApp notification to the user.

## Use Cases

1. **Continuous Monitoring:** The system runs continuously in the background, checking for new availability at a configurable interval.
2. **Targeted Searching:** The user can specify exactly which campsites they are interested in monitoring via a JSON file.
3. **Blackout Dates:** The user can define weekends they are unavailable, ensuring no notifications are sent for these dates.
4. **Strict Filtering:** The system automatically ignores ADA-accessible-only sites and non-overnight facilities (e.g., group picnic areas).
5. **Weekend Focus:** The system explicitly looks for contiguous availability spanning Friday night through Sunday morning.
6. **Instant Notification:** When a valid spot is found, the user receives an immediate alert via WhatsApp.
7. **Anti-Ban Evasion:** The system routes requests through NordVPN, rotating IPs to avoid triggering the website's rate limits or bot-protection mechanisms.

## Architecture

*   **Language:** Python 3.10+ (ideal for scripting, web scraping, and scheduling).
*   **Core Components:**
    *   **Configuration Manager:** Parses and validates the `config.json` file.
    *   **Scraping Engine:** Interfaces with gooutsideandplay.org. Will prioritize reverse-engineering any internal JSON/AJAX APIs for efficiency. If none exist, it will fall back to HTML parsing using `requests` and `BeautifulSoup`, or a headless browser like `Playwright` if the site relies heavily on client-side rendering.
    *   **VPN Controller:** Manages IP rotation by interfacing with the host system's NordVPN installation (e.g., executing `nordvpn connect <region>` via subprocess).
    *   **Notification Service:** Handles sending WhatsApp messages, leveraging the Twilio API for reliable delivery.
    *   **Scheduler/Daemon:** The main execution loop that orchestrates the VPN rotation, scraping, and notification logic based on the configured interval.

## Implementation (Phased)

### Phase 1: Configuration & Core Logic
*   Define the JSON configuration schema.
*   Implement the `ConfigManager` to load and validate settings.
*   Implement date/time utility functions to calculate upcoming Friday-Sunday weekend blocks and filter out blackout dates.

**Proposed JSON Config Format (`config.json`):**
```json
{
  "campsites": [
    "Coyote Lake",
    "Uvas Canyon"
  ],
  "blackout_weekends": [
    "2026-04-03", 
    "2026-04-17"  
  ],
  "preferences": {
    "exclude_ada": true,
    "only_overnight": true,
    "poll_interval_minutes": 15
  },
  "notifications": {
    "whatsapp_to_number": "+1234567890"
  }
}
```
*(Note: API keys for Twilio and NordVPN credentials should be managed via environment variables or a `.env` file for security, not in this config file.)*

### Phase 2: Scraping & Filtering
*   Analyze gooutsideandplay.org network traffic to identify endpoint URLs, required headers, and session management (cookies/tokens).
*   Develop the `Scraper` class to query availability for the target dates and locations.
*   Implement logic to parse the response and apply filters (remove ADA sites, ensure overnight campground type, verify contiguous Friday-Sunday availability).

### Phase 3: VPN Integration
*   Develop the `VPNController` to interact with the NordVPN CLI tool.
*   Implement an IP rotation strategy (e.g., connect to a new random US server before every N requests or upon receiving a 403 Forbidden/Rate Limit response).
*   Add connection verification logic to ensure the VPN is active before scraping.

### Phase 4: Notifications & Daemonization
*   Integrate the Twilio WhatsApp API into a `NotificationService`.
*   Implement a caching mechanism (e.g., a simple SQLite DB or in-memory set) to track recently found spots and avoid sending duplicate notifications for the same opening.
*   Construct the main execution loop (`main.py`) that ties all components together and runs persistently.

## Files Summary

*   `config.json`: User configuration file.
*   `.env`: Secure storage for API keys and credentials.
*   `main.py`: The entry point and main scheduler loop.
*   `src/config.py`: Logic for reading and validating the JSON configuration.
*   `src/scraper.py`: Logic for communicating with gooutsideandplay.org and parsing data.
*   `src/vpn.py`: NordVPN CLI wrapper and rotation logic.
*   `src/notifier.py`: WhatsApp (Twilio) integration.
*   `src/models.py`: Data classes representing Campgrounds, Availability, etc.
*   `requirements.txt`: Python package dependencies.
*   `README.md`: Setup, installation, and execution instructions.

## Definition of Done

*   [ ] The application successfully reads and validates `config.json`.
*   [ ] The scraper accurately retrieves availability data from gooutsideandplay.org.
*   [ ] The application correctly filters out ADA sites and non-overnight facilities.
*   [ ] The application correctly identifies contiguous Friday-Sunday availability while respecting blackout weekends.
*   [ ] The VPN integration successfully rotates IP addresses via NordVPN.
*   [ ] A WhatsApp notification is successfully delivered when a valid spot is found.
*   [ ] The application runs continuously as a daemon/scheduled task.
*   [ ] The system does not send spam/duplicate notifications for the same opening within a reasonable timeframe.
*   [ ] Basic unit tests for date calculation and filtering logic are passing.

## Risks

*   **Scraping Fragility:** Website structure or internal APIs may change without notice, breaking the scraper.
*   **Aggressive Rate Limiting:** Even with VPN rotation, the site may employ advanced bot-detection (e.g., Cloudflare, reCAPTCHA) that blocks headless requests.
*   **Stateful Booking:** The site may require complex session management (cookies, tokens) that is difficult to replicate programmatically.
*   **Notification Costs:** Depending on the frequency of findings, Twilio API usage could incur minor costs.
*   **VPN Reliability:** The NordVPN CLI tool may occasionally hang or fail to connect, requiring robust error handling and retry logic in the script.

## Security

*   **Credential Management:** Twilio API keys, WhatsApp sender IDs, and NordVPN credentials must never be hardcoded or stored in version control. They must be injected via environment variables (`.env`).
*   **Data Minimization:** Do not log full HTTP responses or sensitive user data; only log actionable metrics and errors.
*   **Local Execution:** Assuming this tool runs on a trusted local server/machine (e.g., a home server or Raspberry Pi) to leverage the local NordVPN installation securely.

## Dependencies

*   **Python 3.10+**
*   **Libraries:**
    *   `requests` or `httpx` (HTTP client)
    *   `beautifulsoup4` (HTML parsing, if necessary)
    *   `twilio` (WhatsApp API integration)
    *   `pydantic` (JSON configuration validation)
    *   `python-dotenv` (Environment variable management)
    *   `schedule` (For the polling loop)
*   **System Tools:**
    *   `nordvpn` CLI application installed and authenticated on the host system.

## Open Questions

1.  **Direct API vs. Web Scraping:** Can we identify a stable JSON endpoint used by the gooutsideandplay.org frontend, or are we forced to parse HTML? (Network analysis required during Phase 2).
2.  **Notification Strategy:** Should we use Twilio (requires account setup and minimal cost) or explore alternative WhatsApp integration methods (e.g., `whatsapp-web.js` running in a headless browser to send from a personal number for free)? Twilio is recommended for reliability.
3.  **VPN Interface:** Is it better to use the NordVPN CLI tool to rotate the entire system's network interface, or configure NordVPN proxy settings (if available) specifically for the Python `requests` session? Proxies are less intrusive to the host system.
4.  **Campsite Identification:** How does gooutsideandplay.org identify campsites internally? We may need a mapping between the friendly names in the `config.json` and internal IDs used in the system.
5.  **Polling Frequency:** What is the optimal polling interval (e.g., 15 minutes, 1 hour) that balances the likelihood of catching a cancellation with the risk of triggering bot-protection mechanisms?