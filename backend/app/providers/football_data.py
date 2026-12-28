"""A minimal football-data.org v4 client, not yet connected to ingestion.

Documented competition subresources:
https://docs.football-data.org/general/v4/competition.html
"""

import json
import re
from typing import Any, Protocol
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Never forward an API key to a redirect destination.
        raise HTTPError(req.full_url, code, "Provider redirect rejected", headers, fp)


class FootballDataProvider(Protocol):
    def get_fixtures(self, competition: str) -> dict[str, Any]: ...
    def get_standings(self, competition: str, season: int | None = None) -> dict[str, Any]: ...
    def get_teams(self, competition: str) -> dict[str, Any]: ...


class FootballDataOrg:
    BASE_URL = "https://api.football-data.org/v4"

    def __init__(self, api_key: str):
        if not api_key or not api_key.strip():
            raise ValueError("A football-data.org API key is required")
        self._api_key = api_key

    def _get(self, competition: str, resource: str, query: str = "") -> dict[str, Any]:
        # Limit the path segment to competition codes or IDs, never arbitrary URLs.
        if not re.fullmatch(r"[A-Za-z0-9]+", competition):
            raise ValueError("Invalid competition code")
        request = Request(f"{self.BASE_URL}/competitions/{competition}/{resource}{query}", headers={"X-Auth-Token": self._api_key, "Accept": "application/json"})
        with build_opener(_NoRedirects()).open(request, timeout=15) as response:
            data = json.load(response)
        if not isinstance(data, dict):
            raise ValueError("Provider returned a non-object JSON response")
        return data

    def get_fixtures(self, competition: str) -> dict[str, Any]:
        # This resource includes completed and scheduled matches, not only fixtures.
        return self._get(competition, "matches")

    def get_standings(self, competition: str, season: int | None = None) -> dict[str, Any]:
        # season is the starting year, e.g. 2025 for 2025-26.
        query = "" if season is None else f"?season={int(season)}"
        return self._get(competition, "standings", query)

    def get_teams(self, competition: str) -> dict[str, Any]:
        return self._get(competition, "teams")
