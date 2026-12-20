"""Tests for the 17track API client and Universal shipper 17track integration."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.mail_and_packages.tracking.seventeen_track import (
    SeventeenTrackClient,
)


def _make_hass():
    return MagicMock()


def _mock_session(json_data=None, raise_exc=None, status=200):
    """Build a mock aiohttp session that returns json_data on POST."""
    resp = AsyncMock()
    resp.status = status
    resp.raise_for_status = MagicMock(
        side_effect=raise_exc if raise_exc and status >= 400 else None
    )
    if json_data is not None:
        resp.json = AsyncMock(return_value=json_data)

    cm = AsyncMock()
    cm.__aenter__ = AsyncMock(return_value=resp)
    cm.__aexit__ = AsyncMock(return_value=False)

    session = MagicMock()
    session.post = MagicMock(return_value=cm)
    if raise_exc and status < 400:
        session.post = MagicMock(side_effect=raise_exc)
    return session


@pytest.mark.asyncio
async def test_register_calls_api():
    """register() POSTs tracking numbers to the register endpoint."""
    hass = _make_hass()
    session = _mock_session(json_data={"code": 0, "data": {}})
    with patch(
        "custom_components.mail_and_packages.tracking.seventeen_track.async_get_clientsession",
        return_value=session,
    ):
        client = SeventeenTrackClient(hass, "test-key")
        await client.register(["1Z12345E0291980793"])

    session.post.assert_called_once()
    call_kwargs = session.post.call_args
    assert "register" in call_kwargs[0][0]
    assert call_kwargs[1]["json"] == [{"number": "1Z12345E0291980793"}]


@pytest.mark.asyncio
async def test_register_empty_list_skips_api():
    """register() with an empty list makes no API call."""
    hass = _make_hass()
    session = MagicMock()
    with patch(
        "custom_components.mail_and_packages.tracking.seventeen_track.async_get_clientsession",
        return_value=session,
    ):
        client = SeventeenTrackClient(hass, "test-key")
        await client.register([])

    session.post.assert_not_called()


@pytest.mark.asyncio
async def test_get_status_batch_returns_parsed_status():
    """get_status_batch() parses the v2.2 track_info response shape.

    Regression test: the client previously parsed the v1 "track"/"e"/"z0"
    shape, which api.17track.net/track/v2.2 never returns -- every real
    lookup came back as status Unknown, so delivered packages stayed
    "delivering" forever. Response shape here mirrors a captured live
    v2.2 response.
    """
    api_response = {
        "code": 0,
        "data": {
            "accepted": [
                {
                    "number": "1Z12345E0291980793",
                    "carrier": 100066,
                    "track_info": {
                        "latest_status": {
                            "status": "InTransit",
                            "sub_status": "InTransit_Other",
                        },
                        "latest_event": {
                            "time_iso": "2024-06-20T10:00:00Z",
                            "description": "In transit to destination",
                            "location": "Frankfurt, DE",
                        },
                    },
                }
            ],
            "rejected": [],
        },
    }
    hass = _make_hass()
    session = _mock_session(json_data=api_response)
    with patch(
        "custom_components.mail_and_packages.tracking.seventeen_track.async_get_clientsession",
        return_value=session,
    ):
        client = SeventeenTrackClient(hass, "test-key")
        result = await client.get_status_batch(["1Z12345E0291980793"])

    assert "1Z12345E0291980793" in result
    info = result["1Z12345E0291980793"]
    assert info["status"] == "InTransit"
    assert info["status_code"] == 10
    assert info["last_location"] == "Frankfurt, DE"


@pytest.mark.asyncio
async def test_get_status_batch_delivered():
    """A Delivered latest_status maps to status_code 40."""
    api_response = {
        "code": 0,
        "data": {
            "accepted": [
                {
                    "number": "00340434650122256337",
                    "track_info": {
                        "latest_status": {"status": "Delivered"},
                        "latest_event": {
                            "time_iso": "2026-06-24T12:19:00+02:00",
                            "description": "The shipment has been successfully delivered",
                            "location": "DE",
                        },
                    },
                }
            ],
            "rejected": [],
        },
    }
    hass = _make_hass()
    session = _mock_session(json_data=api_response)
    with patch(
        "custom_components.mail_and_packages.tracking.seventeen_track.async_get_clientsession",
        return_value=session,
    ):
        client = SeventeenTrackClient(hass, "test-key")
        result = await client.get_status_batch(["00340434650122256337"])

    assert result["00340434650122256337"]["status"] == "Delivered"
    assert result["00340434650122256337"]["status_code"] == 40


@pytest.mark.asyncio
async def test_batches_are_chunked_at_api_limit():
    """More than 40 numbers must be split across multiple API requests.

    Regression test: a single request with 186 numbers was rejected by the
    API with code -18010014 (observed live), silently losing all statuses.
    """
    api_response = {"code": 0, "data": {"accepted": [], "rejected": []}}
    hass = _make_hass()
    session = _mock_session(json_data=api_response)
    with patch(
        "custom_components.mail_and_packages.tracking.seventeen_track.async_get_clientsession",
        return_value=session,
    ):
        client = SeventeenTrackClient(hass, "test-key")
        await client.get_status_batch([f"NUM{i:04d}" for i in range(100)])

    assert session.post.call_count == 3  # 40 + 40 + 20
    for call in session.post.call_args_list:
        assert len(call[1]["json"]) <= 40


@pytest.mark.asyncio
async def test_get_status_batch_rejected_number():
    """Rejected tracking numbers are returned with status 'Unknown'."""
    api_response = {
        "code": 0,
        "data": {
            "accepted": [],
            "rejected": [{"number": "INVALID123", "error": {"code": -18019901}}],
        },
    }
    hass = _make_hass()
    session = _mock_session(json_data=api_response)
    with patch(
        "custom_components.mail_and_packages.tracking.seventeen_track.async_get_clientsession",
        return_value=session,
    ):
        client = SeventeenTrackClient(hass, "test-key")
        result = await client.get_status_batch(["INVALID123"])

    assert result["INVALID123"]["status"] == "Unknown"
    assert result["INVALID123"]["status_code"] == -1


@pytest.mark.asyncio
async def test_get_status_batch_network_error_returns_empty():
    """Network errors are caught and an empty dict is returned."""
    hass = _make_hass()
    session = _mock_session(raise_exc=OSError("connection refused"))
    with patch(
        "custom_components.mail_and_packages.tracking.seventeen_track.async_get_clientsession",
        return_value=session,
    ):
        client = SeventeenTrackClient(hass, "test-key")
        result = await client.get_status_batch(["1Z12345E0291980793"])

    assert result == {}


@pytest.mark.asyncio
async def test_get_status_batch_api_error_code_returns_empty():
    """Non-zero API code is logged and an empty dict is returned."""
    api_response = {"code": 401, "data": {}}
    hass = _make_hass()
    session = _mock_session(json_data=api_response)
    with patch(
        "custom_components.mail_and_packages.tracking.seventeen_track.async_get_clientsession",
        return_value=session,
    ):
        client = SeventeenTrackClient(hass, "test-key")
        result = await client.get_status_batch(["1Z12345E0291980793"])

    assert result == {}


@pytest.mark.asyncio
async def test_get_status_batch_empty_list_skips_api():
    """get_status_batch() with an empty list makes no API call."""
    hass = _make_hass()
    session = MagicMock()
    with patch(
        "custom_components.mail_and_packages.tracking.seventeen_track.async_get_clientsession",
        return_value=session,
    ):
        client = SeventeenTrackClient(hass, "test-key")
        result = await client.get_status_batch([])

    session.post.assert_not_called()
    assert result == {}


@pytest.mark.parametrize(
    ("http", "code", "auth", "limited"),
    [
        (401, 0, True, False),
        (200, -18010011, True, False),
        (429, 0, False, True),
        (503, 0, False, False),
    ],
)
async def test_auth_and_backoff(http, code, auth, limited):
    """Stop requests on rejected credentials or throttling, not transient errors."""
    session = _mock_session(
        {"code": code}, status=http, raise_exc=OSError() if http == 503 else None
    )
    with patch(
        "custom_components.mail_and_packages.tracking.seventeen_track.async_get_clientsession",
        return_value=session,
    ):
        for method in ("register", "get_status_batch"):
            client = SeventeenTrackClient(_make_hass(), "test")
            await getattr(client, method)(["test"])
            assert client.auth_failed is auth
            assert client.rate_limited is limited
            if auth or limited:
                before = session.post.call_count
                assert await client.get_status_batch(["test"]) == {}
                assert session.post.call_count == before
