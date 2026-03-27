from __future__ import annotations

from datetime import date

import httpx
import respx

from app.client import ReservationClient


@respx.mock
def test_fetch_ajax_posts_expected_payload():
    route = respx.post("https://gooutsideandplay.org/reservation/getresults.asp").mock(
        return_value=httpx.Response(200, text='{"results": []}')
    )
    with httpx.Client() as http_client:
        client = ReservationClient(http_client)
        body = client.fetch_ajax(
            park_id=8,
            check_in=date(2026, 3, 20),
            check_out=date(2026, 3, 22),
        )

    assert route.called
    sent = route.calls[0].request.content.decode()
    assert "parent_idno=8" in sent
    assert "arrive_date=3%2F20%2F2026" in sent
    assert "depart_date=3%2F22%2F2026" in sent
    assert body == '{"results": []}'


@respx.mock
def test_fetch_html_fallback_uses_expected_query_params():
    route = respx.get("https://gooutsideandplay.org/Index.asp").mock(
        return_value=httpx.Response(200, text="<html></html>")
    )
    with httpx.Client() as http_client:
        client = ReservationClient(http_client)
        body = client.fetch_html_fallback(park_id=3, check_in=date(2026, 3, 20), nights=2)

    assert route.called
    request = route.calls[0].request
    assert request.url.params["actiontype"] == "camping"
    assert request.url.params["park_idno"] == "3"
    assert request.url.params["arrive_date"] == "3/20/2026"
    assert request.url.params["res_length"] == "2"
    assert body == "<html></html>"
