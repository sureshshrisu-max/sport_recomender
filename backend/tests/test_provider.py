"""Saved synthetic response fixtures; no live provider data or requests."""

import copy
import io
import json
from email.message import Message
from pathlib import Path
from urllib.error import HTTPError, URLError

import pytest

from app.providers.football_data import (
    FootballDataOrg,
    ProviderResponseError,
    validate_matches_response,
    validate_standings_response,
    validate_teams_response,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "football_data"


def load_fixture(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def fake_opener(monkeypatch, outcomes):
    """Install an opener whose ``open`` replays outcomes (bytes or exceptions)."""
    calls = []

    def fake_open(request, timeout):
        calls.append((request.full_url, request.get_header("X-auth-token"), timeout))
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return io.BytesIO(outcome)

    class FakeOpener:
        open = staticmethod(fake_open)

    monkeypatch.setattr("app.providers.football_data.build_opener", lambda *_: FakeOpener())
    return calls


def http_error(status, retry_after=None):
    headers = Message()
    if retry_after is not None:
        headers["Retry-After"] = retry_after
    return HTTPError("https://api.football-data.org/v4/competitions/PL/teams", status, "synthetic", headers, io.BytesIO(b""))


@pytest.mark.parametrize(("method", "resource", "fixture"), [
    ("get_fixtures", "matches", "matches.json"),
    ("get_standings", "standings", "standings.json"),
    ("get_teams", "teams", "teams.json"),
])
def test_client_uses_documented_resource_and_returns_saved_fixture(monkeypatch, method, resource, fixture):
    payload = (FIXTURES / fixture).read_bytes()
    calls = fake_opener(monkeypatch, [payload])
    assert getattr(FootballDataOrg("test-only-token"), method)("PL") == json.loads(payload)
    assert calls == [(f"https://api.football-data.org/v4/competitions/PL/{resource}", "test-only-token", 15)]


def test_client_rejects_missing_key_and_path_injection():
    with pytest.raises(ValueError):
        FootballDataOrg("")
    with pytest.raises(ValueError):
        FootballDataOrg("test-only-token").get_teams("../other")


def test_saved_fixtures_pass_shape_validation():
    validate_teams_response(load_fixture("teams.json"))
    validate_standings_response(load_fixture("standings.json"))
    validate_standings_response(load_fixture("previous_standings.json"))
    validate_matches_response(load_fixture("matches.json"))


@pytest.mark.parametrize(("validate", "fixture", "mutate"), [
    (validate_teams_response, "teams.json", lambda d: d.pop("teams")),
    (validate_teams_response, "teams.json", lambda d: d["teams"][0].update(id="101")),
    (validate_teams_response, "teams.json", lambda d: d["teams"][0].update(name="")),
    (validate_standings_response, "standings.json", lambda d: d["standings"][0]["table"][0].pop("points")),
    (validate_standings_response, "standings.json", lambda d: d["standings"][0].update(table=[])),
    (validate_standings_response, "standings.json", lambda d: d.pop("competition")),
    (validate_matches_response, "matches.json", lambda d: d.update(matches={"id": 1})),
    (validate_matches_response, "matches.json", lambda d: d["matches"][0].update(status=None)),
    (validate_matches_response, "matches.json", lambda d: d["matches"][0]["homeTeam"].update(id=None)),
])
def test_shape_validation_rejects_malformed_payloads(validate, fixture, mutate):
    payload = copy.deepcopy(load_fixture(fixture))
    mutate(payload)
    with pytest.raises(ProviderResponseError):
        validate(payload)


def test_client_does_not_retry_malformed_shape(monkeypatch):
    calls = fake_opener(monkeypatch, [b'{"unexpected": true}'])
    delays = []
    client = FootballDataOrg("test-only-token", sleep=delays.append)
    with pytest.raises(ProviderResponseError):
        client.get_teams("PL")
    assert len(calls) == 1 and delays == []


def test_client_retries_429_honouring_retry_after_then_succeeds(monkeypatch):
    payload = (FIXTURES / "teams.json").read_bytes()
    calls = fake_opener(monkeypatch, [http_error(429, "7"), payload])
    delays = []
    client = FootballDataOrg("test-only-token", sleep=delays.append)
    assert client.get_teams("PL") == json.loads(payload)
    assert len(calls) == 2 and delays == [7.0]


@pytest.mark.parametrize("status", [500, 502, 503, 504])
def test_client_retries_transient_5xx_with_backoff(monkeypatch, status):
    payload = (FIXTURES / "teams.json").read_bytes()
    fake_opener(monkeypatch, [http_error(status), payload])
    delays = []
    client = FootballDataOrg("test-only-token", base_delay_seconds=0.25, sleep=delays.append)
    assert client.get_teams("PL") == json.loads(payload)
    assert delays == [0.25]


def test_client_retries_transport_errors_and_truncated_json(monkeypatch):
    payload = (FIXTURES / "teams.json").read_bytes()
    fake_opener(monkeypatch, [URLError("connection reset"), b"{truncated", payload])
    delays = []
    client = FootballDataOrg("test-only-token", base_delay_seconds=0.1, sleep=delays.append)
    assert client.get_teams("PL") == json.loads(payload)
    assert delays == [0.1, 0.2]


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_client_does_not_retry_other_4xx(monkeypatch, status):
    calls = fake_opener(monkeypatch, [http_error(status)])
    delays = []
    client = FootballDataOrg("test-only-token", sleep=delays.append)
    with pytest.raises(HTTPError) as excinfo:
        client.get_teams("PL")
    assert excinfo.value.code == status
    assert len(calls) == 1 and delays == []


def test_client_gives_up_after_bounded_attempts(monkeypatch):
    calls = fake_opener(monkeypatch, [http_error(503), http_error(503), http_error(503)])
    delays = []
    client = FootballDataOrg("test-only-token", max_attempts=3, base_delay_seconds=0.1, sleep=delays.append)
    with pytest.raises(HTTPError):
        client.get_teams("PL")
    assert len(calls) == 3 and delays == [0.1, 0.2]


def test_retry_after_delay_is_capped(monkeypatch):
    payload = (FIXTURES / "teams.json").read_bytes()
    fake_opener(monkeypatch, [http_error(429, "3600"), payload])
    delays = []
    client = FootballDataOrg("test-only-token", max_delay_seconds=5, sleep=delays.append)
    assert client.get_teams("PL") == json.loads(payload)
    assert delays == [5.0]
