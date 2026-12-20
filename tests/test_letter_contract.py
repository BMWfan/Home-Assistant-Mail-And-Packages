"""Synthetic DHL preview responses, token rotation and failed downloads."""

from http.cookies import SimpleCookie
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant.common import MockConfigEntry

from custom_components.mail_and_packages.const import CONF_DHL_BRIEF_TOKENS, DOMAIN
from custom_components.mail_and_packages.coordinator import MailDataUpdateCoordinator
from custom_components.mail_and_packages.shippers import dhl_briefankundigung as dhl

URL = "https://briefankuendigung.enplify.dhl.de/sample"
TOKENS = {"id_token": "dummy", "expires_at": 9999999999}


def response(body, status=200):
    """Provide an isolated HTTP context manager."""
    r = MagicMock(status=status)
    r.json = AsyncMock(return_value=body)
    r.text = AsyncMock(return_value="sensitive-body")
    r.read = AsyncMock(return_value=b"synthetic")
    r.cookies = SimpleCookie()
    if status >= 400:
        r.raise_for_status.side_effect = OSError("service unavailable")
    cm = AsyncMock()
    cm.__aenter__.return_value = r
    return cm


@pytest.fixture
def session():
    """Replace both HTTP transports."""
    with patch.object(
        dhl, "async_get_clientsession", return_value=MagicMock()
    ) as client:
        yield client.return_value


async def test_rotation_and_grouped_letters(hass, session, tmp_path):
    """Recover the date, strip URL parameters and reuse only a valid image cookie."""
    client = dhl.DHLBriefankundigungClient(hass, {"refresh_token": "old"})
    session.post.return_value = response({**TOKENS, "refresh_token": "new"})
    session.get.return_value = response(
        {
            "currentAdvice": [
                None,
                {"date": "01.02.2026", "advices": [42, {"image_url": URL + "?x=1"}]},
            ],
            "accessTokenUrl": URL,
            "grantToken": "dummy",
        }
    )
    letters = await client.fetch_letters()
    assert letters == [
        {"date": "01.02.2026", "id": "sample", "image_url": URL + "?x=1"}
    ]
    assert client.tokens["refresh_token"] == "new"
    grant = response({}, 204)
    grant.__aenter__.return_value.cookies["AccessToken"] = "cookie"
    session.post.return_value = grant
    session.get.return_value = response({})
    path = str(tmp_path / "nested" / "preview.jpg")
    with patch.object(dhl, "_decrypt_image", return_value=b"image") as decrypt:
        assert await client.fetch_and_decrypt_image(URL, path) == path
        decrypt.assert_called_once_with(b"synthetic", "sample")
    assert (tmp_path / "nested" / "preview.jpg").read_bytes() == b"image"
    assert session.get.call_args.kwargs["headers"]["Cookie"] == "AccessToken=cookie"
    session.get.return_value = response({}, 403)
    assert await client.fetch_and_decrypt_image(URL, path) is None
    assert session.post.call_count == 2
    session.post.return_value = response({})
    assert await client.fetch_and_decrypt_image(URL, path) is None
    session.post.return_value = response({}, 503)
    assert await client.fetch_and_decrypt_image(URL, path) is None


@pytest.mark.parametrize(
    ("status", "body", "expected", "failed"),
    [
        (200, [{"id": "a"}], [{"id": "a"}], False),
        (200, 42, [], False),
        (401, {}, [], True),
        (503, {}, [], False),
    ],
)
async def test_advice_shapes(hass, session, status, body, expected, failed):
    """Separate unsupported responses and temporary errors from login failures."""
    client = dhl.DHLBriefankundigungClient(hass, TOKENS)
    session.get.return_value = response(body, status)
    assert await client.fetch_letters() == expected
    assert client.auth_failed is failed


async def test_missing_and_rejected_credentials(hass, session, caplog):
    """Do not make an unauthenticated request or expose an OAuth response."""
    client = dhl.DHLBriefankundigungClient(hass, {})
    assert await client.fetch_letters() == []
    assert client.auth_failed
    session.get.assert_not_called()
    session.post.return_value = response({}, 400)
    with pytest.raises(OSError):
        await dhl.exchange_code(hass, "dummy", "test")
    assert "sensitive-body" not in caplog.text
    assert dhl.extract_code("dhllogin://callback?code=ok") == "ok"
    assert dhl.extract_code(" raw ") == "raw"


async def test_failed_image_is_never_saved(hass, session, tmp_path):
    """Invalid or unwritable previews must not publish a file."""
    client = dhl.DHLBriefankundigungClient(hass, TOKENS)
    path = tmp_path / "preview.jpg"
    assert await client.fetch_and_decrypt_image(URL, str(path)) is None
    client._image_access_token = "cookie"
    session.get.return_value = response({})
    assert await client.fetch_and_decrypt_image(URL, str(path)) is None
    with (
        patch.object(dhl, "_decrypt_image", return_value=b"ok"),
        patch.object(dhl, "_write_file", side_effect=OSError),
    ):
        assert await client.fetch_and_decrypt_image(URL, str(path)) is None
    assert not path.exists()


async def test_dhl_repair_and_empty_day_rotation(hass, session):
    """Keep rotated tokens on quiet days and recover an entry-specific repair."""
    data = {
        "host": "example.invalid",
        "scan_interval": 5,
        CONF_DHL_BRIEF_TOKENS: {"refresh_token": "old"},
    }
    entry = MockConfigEntry(domain=DOMAIN, data=data)
    entry.add_to_hass(hass)
    c = MailDataUpdateCoordinator(hass, data, entry)
    out = {}
    session.post.return_value = response({}, 401)
    await c._fetch_dhl_brief(hass, out)
    key = (DOMAIN, c._issue_id("dhl_brief_auth_failed"))
    assert key in ir.async_get(hass).issues
    session.post.return_value = response({**TOKENS, "refresh_token": "new"})
    session.get.return_value = response([])
    await c._fetch_dhl_brief(hass, out)
    assert key not in ir.async_get(hass).issues
    assert entry.data[CONF_DHL_BRIEF_TOKENS]["refresh_token"] == "new"
    assert out == {"dhl_brief_anzahl": 0, "dhl_brief_letters": []}
    session.get.return_value = response(
        [
            {"id": "sample", "date": "01.02.2026", "image_url": URL},
            {"adviceId": "b", "deliveryDate": "02.02.2026"},
        ]
    )
    with patch.object(
        dhl.DHLBriefankundigungClient,
        "fetch_and_decrypt_image",
        return_value="preview.jpg",
    ) as fetch:
        await c._fetch_dhl_brief(hass, out)
        fetch.assert_awaited_once()
    assert out["dhl_brief_anzahl"] == 2
    assert out["dhl_brief_letters"][0]["image_path"] == "preview.jpg"
