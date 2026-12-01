"""Sidebar section results come from Slack's browser-session endpoints, never guessed."""

from unittest.mock import AsyncMock, patch

import pytest

import slack_mcp_server as sms


@pytest.mark.asyncio
async def test_channel_sections_use_client_channels_membership_map(monkeypatch):
    monkeypatch.setattr(sms, "SLACK_BOT_TOKEN", "")
    monkeypatch.setattr(sms, "SLACK_TEAM_ID", "T123")
    calls = []

    async def request(url, method="POST", payload=None):
        calls.append((url.rsplit("/", 1)[-1], method, payload))
        return {
            "ok": True,
            "sections": {
                "channel_sections": [
                    {
                        "channel_section_id": "S1",
                        "name": "Starred",
                        "type": "stars",
                        "emoji": "",
                        "channel_ids": ["C1", "C2"],
                    },
                    {
                        "channel_section_id": "S2",
                        "name": "Customer work",
                        "type": "custom",
                        "emoji": "hammer_and_wrench",
                        "channel_ids": [],
                    },
                ]
            },
        }

    with patch.object(sms, "make_request", side_effect=request):
        result = await sms.get_channel_sections()

    assert calls == [("client.channels", "POST", None)]
    assert result["team_id"] == "T123"
    assert result["section_count"] == 2
    assert result["starred_section_id"] == "S1"
    assert result["starred_channel_ids"] == ["C1", "C2"]
    assert "note" not in result

    starred, named = result["sections"]
    assert starred["id"] == "S1"
    assert starred["is_starred"] is True
    assert named["name"] == "Customer work"
    assert named["emoji"] == "hammer_and_wrench"
    assert named["position"] == 1
    assert named["channel_count"] == 0


@pytest.mark.asyncio
async def test_channel_sections_fall_back_to_channel_sections_list(monkeypatch):
    monkeypatch.setattr(sms, "SLACK_BOT_TOKEN", "")
    monkeypatch.setattr(sms, "SLACK_TEAM_ID", "T123")

    calls = []

    async def request(url, method="POST", payload=None):
        calls.append(url.rsplit("/", 1)[-1])
        if url.endswith("/client.channels"):
            return {"ok": False, "error": "unknown_method"}
        return {
            "ok": True,
            "channel_sections": [
                {
                    "id": "S1",
                    "name": "Starred",
                    "channel_ids": ["C9"],
                    "last_updated": 1700,
                }
            ],
        }

    with patch.object(sms, "make_request", side_effect=request):
        result = await sms.get_channel_sections()

    section = result["sections"][0]
    assert section["id"] == "S1"
    assert section["channel_ids"] == ["C9"]
    assert section["last_updated"] == 1700
    assert result["starred_channel_ids"] == ["C9"]
    assert calls == ["client.channels", "users.channelSections.list"]


@pytest.mark.asyncio
async def test_channel_sections_prefer_enterprise_session(monkeypatch):
    monkeypatch.setattr(sms, "SLACK_BOT_TOKEN", "")
    monkeypatch.setattr(sms, "SLACK_TEAM_ID", "")

    async def request(url, method="POST", payload=None):
        if url.endswith("/auth.test"):
            return {"ok": True, "team_id": "T123", "enterprise_id": "E999"}
        assert url.endswith("/client.channels")
        assert payload is None
        return {"ok": True, "sections": {"channel_sections": []}}

    with patch.object(sms, "make_request", side_effect=request):
        result = await sms.get_channel_sections()

    assert result["team_id"] == "E999"
    assert result["section_count"] == 0
    assert result["starred_channel_ids"] is None
    assert "no section flagged as starred" in result["note"]


@pytest.mark.asyncio
async def test_channel_sections_surface_slack_scope_error(monkeypatch):
    monkeypatch.setattr(sms, "SLACK_BOT_TOKEN", "")
    monkeypatch.setattr(sms, "SLACK_TEAM_ID", "T123")

    with patch.object(sms, "make_request", new_callable=AsyncMock) as request:
        request.side_effect = [
            {"ok": False, "error": "missing_scope"},
            {"ok": False, "error": "missing_scope"},
        ]
        result = await sms.get_channel_sections()

    assert result["slack_error"] == "missing_scope"
    assert "missing_scope" in result["error"]
    assert "hint" in result
    assert request.await_count == 2


@pytest.mark.asyncio
async def test_channel_sections_report_missing_section_list(monkeypatch):
    monkeypatch.setattr(sms, "SLACK_BOT_TOKEN", "")
    monkeypatch.setattr(sms, "SLACK_TEAM_ID", "T123")

    with patch.object(sms, "make_request", new_callable=AsyncMock) as request:
        request.side_effect = [{"ok": True}, {"ok": True}]
        result = await sms.get_channel_sections()

    assert result == {
        "error": "Slack did not return a channel section list.",
        "team_id": "T123",
    }


@pytest.mark.asyncio
async def test_bot_token_does_not_claim_sidebar_sections(monkeypatch):
    monkeypatch.setattr(sms, "SLACK_BOT_TOKEN", "xoxb-test")
    with patch.object(sms, "make_request", new_callable=AsyncMock) as request:
        result = await sms.get_channel_sections()

    assert "error" in result
    request.assert_not_awaited()
