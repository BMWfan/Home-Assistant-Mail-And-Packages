"""Contract checks for transport retries, authentication forms and preview availability."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.components.sensor import SensorEntityDescription
from pytest_homeassistant.common import MockConfigEntry

from custom_components.mail_and_packages import config_flow as flows
from custom_components.mail_and_packages.camera import DhlBriefCamera
from custom_components.mail_and_packages.const import CONF_17TRACK_API_KEY, DOMAIN
from custom_components.mail_and_packages.coordinator import MailDataUpdateCoordinator
from custom_components.mail_and_packages.sensor import PackagesSensor
from custom_components.mail_and_packages.utils import imap


@pytest.mark.parametrize("reconfigure", [False, True])
async def test_auth_forms(hass, reconfigure):
    """Match form IDs to actual handlers and rotate the challenge on failure."""
    flow = flows.MailAndPackagesFlowHandler()
    flow.hass = hass
    flow._data = {"host": "example.invalid"}
    entry = MockConfigEntry(domain=DOMAIN, data=flow._data)
    entry.add_to_hass(hass)
    flow._entry = entry
    auth = (
        flow.async_step_reconfig_dhl_brief_auth
        if reconfigure
        else flow.async_step_config_dhl_brief_auth
    )
    result = await auth()
    assert getattr(flow, "async_step_" + result["step_id"]) == auth
    original = flow._dhl_code_verifier
    assert (await auth({"dhl_brief_code": ""}))["errors"]
    assert flow._dhl_code_verifier != original
    with patch.object(flows, "exchange_code", side_effect=TimeoutError):
        assert (await auth({"dhl_brief_code": "test"}))["errors"]
    with (
        patch.object(flows, "exchange_code", return_value={"id_token": "dummy"}),
        patch.object(
            hass.config_entries, "async_reload", new_callable=AsyncMock
        ) as reload_entry,
    ):
        result = await auth({"dhl_brief_code": "test"})
        assert result["type"] == ("abort" if reconfigure else "create_entry")
        assert reload_entry.await_count == int(reconfigure)
    tracking = (
        flow.async_step_reconfig_seventeen_track
        if reconfigure
        else flow.async_step_seventeen_track
    )
    form = await tracking()
    assert getattr(flow, "async_step_" + form["step_id"]) == tracking
    assert (await tracking({CONF_17TRACK_API_KEY: " "}))["errors"]
    with patch.object(
        flow,
        "_route_after_reconfig_2" if reconfigure else "_route_after_config_2",
        return_value="next",
    ):
        assert await tracking({CONF_17TRACK_API_KEY: " new "}) == "next"
    assert flow._data[CONF_17TRACK_API_KEY] == "new"


async def test_camera_and_attribute_contract(hass, tmp_path):
    """Use a readable preview, then fall back on missing and unreadable files."""
    entry = MockConfigEntry(
        domain=DOMAIN, data={"host": "test.invalid", "scan_interval": 5}
    )
    c = MailDataUpdateCoordinator(hass, entry.data, entry)
    camera = DhlBriefCamera(hass, entry, c)
    assert not camera.should_poll
    assert camera.device_info["connections"] == {(DOMAIN, entry.entry_id)}
    image = tmp_path / "www" / "preview.jpg"
    image.parent.mkdir()
    image.write_bytes(b"synthetic")
    c.data = {
        "dhl_brief_letters": [{"id": "1", "date": "today", "image_path": str(image)}]
    }
    assert camera.available
    assert await camera.async_camera_image() == b"synthetic"
    assert camera.extra_state_attributes["letter_count"] == 1
    sensor = PackagesSensor(
        entry, SensorEntityDescription(key="dhl_brief_anzahl", name="DHL"), c
    )
    assert sensor.extra_state_attributes["letters"][0]["image"] == "/local/preview.jpg"
    with patch.object(camera, "async_write_ha_state") as write:
        camera._handle_coordinator_update()
        write.assert_called_once()
    with patch.object(hass, "async_add_executor_job", side_effect=OSError):
        assert await camera.async_camera_image() is None
    image.unlink()
    assert (await camera.async_camera_image()).startswith(b"GIF")
    c.data = {"universal_tracking_details": [{"number": "abc"}]}
    sensor = PackagesSensor(
        entry, SensorEntityDescription(key="universal_packages", name="Universal"), c
    )
    assert sensor.extra_state_attributes == {
        "tracking_schema_version": 1,
        "config_entry_id": entry.entry_id,
        "tracking_details": [{"number": "abc"}],
    }
    c.last_update_success = False
    assert not sensor.available


async def test_folder_reconnect_preserves_search_cache(hass):
    """Reconnect once, preserve previous folder results and avoid repeated scans."""
    old = MagicMock(
        _folders=["one", "two"],
        _hass=hass,
        _search_cache={("one", "q"): [b"1"]},
        _login_kwargs={"host": "test.invalid"},
    )
    new = MagicMock()
    query = imap.QuerySpec("q", (), (), "01-Jan-2026")
    old.uid_search = AsyncMock(side_effect=TimeoutError)
    new.uid_search = AsyncMock(side_effect=OSError)
    with (
        patch.object(imap, "selectfolder", return_value=True),
        patch.object(imap, "logout") as close,
        patch.object(imap, "login", return_value=new),
    ):
        assert await imap.batch_search_folders(old, [query, query]) is new
        close.assert_awaited_once_with(old)
        assert new._search_cache == {("one", "q"): [b"1"], ("two", "q"): []}
        assert await imap.batch_search_folders(new, [query]) is new
        new.uid_search.assert_awaited_once()
        assert await imap.batch_search_folders(new, []) is new


async def test_select_timeout_and_missing_reconnect_parameters():
    """A stalled selection retries once, a rejected folder is not queried."""
    old, new = MagicMock(), MagicMock()
    old._login_kwargs = None
    with pytest.raises(imap.AioImapException):
        await imap._reconnect(old)
    cache = {}
    with (
        patch.object(imap, "selectfolder", side_effect=[TimeoutError, False]),
        patch.object(imap, "_reconnect", return_value=new),
    ):
        assert (
            await imap._batch_search_one_folder(
                old, "mail", [imap.QuerySpec("q", (), (), "")], cache
            )
            is new
        )
    assert cache == {("mail", "q"): []}
    new.uid_search.assert_not_called()


async def test_dhl_skips_incomplete_preview(hass, tmp_path):
    """Use the first readable nonempty letter without a separate filesystem probe."""
    entry = MockConfigEntry(
        domain=DOMAIN, data={"host": "test.invalid", "scan_interval": 5}
    )
    coordinator = MailDataUpdateCoordinator(hass, entry.data, entry)
    camera = DhlBriefCamera(hass, entry, coordinator)
    empty = tmp_path / "empty.jpg"
    empty.touch()
    valid = tmp_path / "ready.jpg"
    valid.write_bytes(b"synthetic letter")
    coordinator.data = {
        "dhl_brief_letters": [
            {"image_path": str(path)}
            for path in (tmp_path / "missing.jpg", empty, valid)
        ]
    }
    assert await camera.async_camera_image() == b"synthetic letter"
    assert camera.extra_state_attributes["file_path"] == str(valid)
    valid.unlink()
    assert (await camera.async_camera_image()).startswith(b"GIF")
    assert camera.extra_state_attributes["file_path"].endswith("mail_none.gif")
