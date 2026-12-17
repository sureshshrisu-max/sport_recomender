"""Synthetic response fixture; no live provider data or requests."""

import io
import json

import pytest

from app.providers.football_data import FootballDataOrg


@pytest.mark.parametrize(("method", "resource"), [("get_fixtures", "matches"), ("get_standings", "standings"), ("get_teams", "teams")])
def test_client_uses_documented_resource_without_live_call(monkeypatch, method, resource):
    seen = []

    def fake_open(request, timeout):
        seen.append((request.full_url, request.get_header("X-auth-token"), timeout))
        return io.BytesIO(json.dumps({"fixture_only": True}).encode())

    class FakeOpener:
        open = staticmethod(fake_open)

    monkeypatch.setattr("app.providers.football_data.build_opener", lambda *_: FakeOpener())
    assert getattr(FootballDataOrg("test-only-token"), method)("PL") == {"fixture_only": True}
    assert seen == [(f"https://api.football-data.org/v4/competitions/PL/{resource}", "test-only-token", 15)]


def test_client_rejects_missing_key_and_path_injection():
    with pytest.raises(ValueError):
        FootballDataOrg("")
    with pytest.raises(ValueError):
        FootballDataOrg("test-only-token").get_teams("../other")
