"""A minimal football-data.org v4 client.

Documented competition subresources:
https://docs.football-data.org/general/v4/competition.html

Failures are bounded: 429 and 5xx responses (and transport errors) are retried
a small number of times with backoff, honouring a ``Retry-After`` header when
the provider sends one. Other 4xx statuses and malformed bodies are not
retried — repeating them cannot help — and raise immediately. Every response
is shape-checked against what ingestion actually reads before it is returned,
so a changed provider payload fails before anything is stored.
"""

import json
import re
import time
from collections.abc import Callable
from typing import Any, Protocol
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})


class ProviderResponseError(ValueError):
    """The provider returned JSON that does not match the expected shape."""


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Never forward an API key to a redirect destination.
        raise HTTPError(req.full_url, code, "Provider redirect rejected", headers, fp)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _fail(message: str) -> None:
    raise ProviderResponseError(message)


def _check(condition: bool, message: str) -> None:
    if not condition:
        _fail(message)


def validate_teams_response(data: Any) -> None:
    _check(isinstance(data, dict), "Teams response must be a JSON object")
    teams = data.get("teams")
    _check(isinstance(teams, list), "Teams response must contain a 'teams' list")
    for team in teams:
        _check(isinstance(team, dict), "Each team must be a JSON object")
        _check(_is_int(team.get("id")), "Each team must have an integer id")
        _check(isinstance(team.get("name"), str) and bool(team["name"].strip()), "Each team must have a name")


def _check_table_row(row: Any) -> None:
    _check(isinstance(row, dict), "Each standings row must be a JSON object")
    team = row.get("team")
    _check(isinstance(team, dict) and _is_int(team.get("id")), "Each standings row must have a team with an integer id")
    for field in ("position", "playedGames", "points", "goalsFor", "goalsAgainst"):
        _check(_is_int(row.get(field)), f"Each standings row must have an integer {field}")


def validate_standings_response(data: Any) -> None:
    _check(isinstance(data, dict), "Standings response must be a JSON object")
    competition = data.get("competition")
    _check(isinstance(competition, dict), "Standings response must contain a competition object")
    _check(_is_int(competition.get("id")), "Competition must have an integer id")
    _check(isinstance(competition.get("name"), str) and bool(competition["name"].strip()), "Competition must have a name")
    standings = data.get("standings")
    _check(isinstance(standings, list) and bool(standings), "Standings response must contain a nonempty standings list")
    for entry in standings:
        _check(isinstance(entry, dict), "Each standings entry must be a JSON object")
        _check(isinstance(entry.get("type"), str), "Each standings entry must have a type")
        _check(isinstance(entry.get("table"), list) and bool(entry["table"]), "Each standings entry must have a nonempty table")
        for row in entry["table"]:
            _check_table_row(row)


def validate_matches_response(data: Any) -> None:
    _check(isinstance(data, dict), "Matches response must be a JSON object")
    matches = data.get("matches")
    _check(isinstance(matches, list), "Matches response must contain a 'matches' list")
    for match in matches:
        _check(isinstance(match, dict), "Each match must be a JSON object")
        _check(_is_int(match.get("id")), "Each match must have an integer id")
        _check(isinstance(match.get("status"), str), "Each match must have a status")
        for side in ("homeTeam", "awayTeam"):
            team = match.get(side)
            # Unassigned/postponed fixtures may have no team yet; ingestion skips them.
            _check(team is None or isinstance(team, dict), f"Each match {side} must be an object or null")
            if isinstance(team, dict):
                _check(_is_int(team.get("id")), f"Each match {side} must have an integer id")


class FootballDataProvider(Protocol):
    def get_fixtures(self, competition: str) -> dict[str, Any]: ...
    def get_standings(self, competition: str, season: int | None = None) -> dict[str, Any]: ...
    def get_teams(self, competition: str) -> dict[str, Any]: ...


def _retry_after_seconds(error: HTTPError) -> float | None:
    headers = getattr(error, "headers", None) or getattr(error, "hdrs", None)
    if headers is None:
        return None
    try:
        raw = headers.get("Retry-After")
    except AttributeError:
        return None
    if raw is None:
        return None
    try:
        seconds = float(raw)
    except (TypeError, ValueError):
        return None  # An HTTP-date Retry-After is not used for backoff.
    return seconds if seconds >= 0 else None


class FootballDataOrg:
    BASE_URL = "https://api.football-data.org/v4"

    def __init__(
        self,
        api_key: str,
        *,
        max_attempts: int = 3,
        base_delay_seconds: float = 0.5,
        max_delay_seconds: float = 30.0,
        timeout: float = 15.0,
        sleep: Callable[[float], None] = time.sleep,
    ):
        if not api_key or not api_key.strip():
            raise ValueError("A football-data.org API key is required")
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        if base_delay_seconds < 0 or max_delay_seconds < base_delay_seconds:
            raise ValueError("Retry delays must be nonnegative and ordered")
        self._api_key = api_key
        self._max_attempts = max_attempts
        self._base_delay_seconds = base_delay_seconds
        self._max_delay_seconds = max_delay_seconds
        self._timeout = timeout
        self._sleep = sleep

    def _delay(self, attempt: int, retry_after: float | None) -> float:
        backoff = self._base_delay_seconds * (2 ** (attempt - 1))
        return min(self._max_delay_seconds, retry_after if retry_after is not None else backoff)

    def _get(self, competition: str, resource: str, query: str = "", *, validate: Callable[[Any], None]) -> dict[str, Any]:
        # Limit the path segment to competition codes or IDs, never arbitrary URLs.
        if not re.fullmatch(r"[A-Za-z0-9]+", competition):
            raise ValueError("Invalid competition code")
        url = f"{self.BASE_URL}/competitions/{competition}/{resource}{query}"
        last_error: Exception | None = None
        for attempt in range(1, self._max_attempts + 1):
            request = Request(url, headers={"X-Auth-Token": self._api_key, "Accept": "application/json"})
            try:
                with build_opener(_NoRedirects()).open(request, timeout=self._timeout) as response:
                    data = json.load(response)
            except HTTPError as exc:
                if exc.code not in RETRYABLE_STATUS_CODES or attempt == self._max_attempts:
                    raise
                last_error = exc
                self._sleep(self._delay(attempt, _retry_after_seconds(exc)))
                continue
            except (URLError, TimeoutError, ConnectionError) as exc:
                if attempt == self._max_attempts:
                    raise
                last_error = exc
                self._sleep(self._delay(attempt, None))
                continue
            except json.JSONDecodeError as exc:
                # A truncated body may be transient; a shape mismatch is not.
                if attempt == self._max_attempts:
                    raise ProviderResponseError("Provider returned invalid JSON") from exc
                last_error = exc
                self._sleep(self._delay(attempt, None))
                continue
            if not isinstance(data, dict):
                raise ProviderResponseError("Provider returned a non-object JSON response")
            validate(data)
            return data
        raise last_error  # pragma: no cover - the loop always returns or raises.

    def get_fixtures(self, competition: str) -> dict[str, Any]:
        # This resource includes completed and scheduled matches, not only fixtures.
        return self._get(competition, "matches", validate=validate_matches_response)

    def get_standings(self, competition: str, season: int | None = None) -> dict[str, Any]:
        # season is the starting year, e.g. 2025 for 2025-26.
        query = "" if season is None else f"?season={int(season)}"
        return self._get(competition, "standings", query, validate=validate_standings_response)

    def get_teams(self, competition: str) -> dict[str, Any]:
        return self._get(competition, "teams", validate=validate_teams_response)
