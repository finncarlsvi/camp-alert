from __future__ import annotations

from datetime import date

import httpx

from app.weekends import format_api_date

BASE_URL = "https://gooutsideandplay.org"
AJAX_ENDPOINT = "/reservation/getresults.asp"


class ReservationClient:
    def __init__(self, http_client: httpx.Client):
        self._client = http_client

    def fetch_ajax(self, *, park_id: int, check_in: date, check_out: date) -> str:
        response = self._client.post(
            f"{BASE_URL}{AJAX_ENDPOINT}",
            data={
                "parent_idno": str(park_id),
                "arrive_date": format_api_date(check_in),
                "depart_date": format_api_date(check_out),
                "cust_type_idno": "",
                "isBuilder": "false",
                "typeUrl": "camping",
                "showsites": "true",
            },
        )
        response.raise_for_status()
        return response.text

    def fetch_html_fallback(self, *, park_id: int, check_in: date, nights: int) -> str:
        response = self._client.get(
            f"{BASE_URL}/Index.asp",
            params={
                "actiontype": "camping",
                "park_idno": str(park_id),
                "arrive_date": format_api_date(check_in),
                "res_length": str(nights),
            },
        )
        response.raise_for_status()
        return response.text
