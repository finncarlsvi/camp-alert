from __future__ import annotations

import httpx

from app.config import AppConfig

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0 Safari/537.36"
)


def create_client(config: AppConfig) -> httpx.Client:
    proxy_url = config.resolved_proxy_url() if config.vpn.enabled else None
    return httpx.Client(
        proxy=proxy_url,
        timeout=config.polling.request_timeout_seconds,
        headers={"User-Agent": DEFAULT_USER_AGENT},
    )


def verify_connectivity(client: httpx.Client, url: str = "https://api.ipify.org?format=json") -> bool:
    try:
        response = client.get(url)
        response.raise_for_status()
        return True
    except httpx.HTTPError:
        return False
