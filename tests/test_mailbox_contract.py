"""Integration boundaries with synthetic mailboxes and no external providers."""

import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from pytest_homeassistant.common import MockConfigEntry

from custom_components.mail_and_packages.calendar import MailDeliveryCalendar
from custom_components.mail_and_packages.const import CONF_17TRACK_API_KEY, DOMAIN
from custom_components.mail_and_packages.coordinator import MailDataUpdateCoordinator
from custom_components.mail_and_packages.event import MailDeliveryEvent
from custom_components.mail_and_packages.repairs import async_create_fix_flow
from custom_components.mail_and_packages.shippers.universal import (
    UniversalTrackingShipper,
)
from custom_components.mail_and_packages.system_health import (
    async_register,
    system_health_info,
)
from tests.const import FAKE_CONFIG_DATA

DATA = {"scan_interval": 5, "host": "test.invalid"}
LEGACY = {
    "manual": {"X": {"carrier": "dpd"}},
    "in_transit": {"dpd": {"X": "2026-01-02"}},
    "history": [{"number": "Y"}],
    "history_backfilled": True,
}


def mailbox(hass):
    """Mailbox."""
    entry = MockConfigEntry(domain=DOMAIN, data=DATA)
    entry.add_to_hass(hass)
    return MailDataUpdateCoordinator(hass, DATA, entry)


async def test_migration_restart_and_rollback(hass):
    """Test migration restart and rollback."""
    legacy = Store(hass, 1, f"{DOMAIN}.tracking")
    await legacy.async_save(LEGACY)
    c = mailbox(hass)
    await c._async_load_tracking()
    assert c._manual_tracking == LEGACY["manual"]
    assert c._in_transit_tracking == LEGACY["in_transit"]
    assert c._history_backfilled
    c._history.append({"number": "Z"})
    await c._async_save_tracking()
    restart = MailDataUpdateCoordinator(hass, DATA, c.config_entry)
    await restart._async_load_tracking()
    assert [x["number"] for x in restart._history] == ["Y", "Z"]
    another = mailbox(hass)
    await another._async_load_tracking()
    assert not another._history and not another._manual_tracking
    assert (await legacy.async_load())["history"] == [{"number": "Y"}]


async def test_ambiguous_migration_cannot_be_claimed_after_removal(hass):
    """Test ambiguous migration cannot be claimed after removal."""
    legacy = Store(hass, 1, f"{DOMAIN}.tracking")
    await legacy.async_save(LEGACY)
    first, second = mailbox(hass), mailbox(hass)
    await first._async_load_tracking()
    assert not first._manual_tracking
    with patch.object(
        hass.config_entries, "async_entries", return_value=[second.config_entry]
    ):
        await second._async_load_tracking()
    assert not second._history
    assert await legacy.async_load() == LEGACY


async def test_multiple_mailboxes_service_and_registry(
    hass, integration_factory, mock_update
):
    """Verify stable entity IDs, scoped mutations and last-unload cleanup."""
    data = {**FAKE_CONFIG_DATA, CONF_17TRACK_API_KEY: "test"}
    a = await integration_factory(data)
    b = await integration_factory({**data, "username": "other@example.invalid"})
    registry = er.async_get(hass)

    def ids(entry):
        return {
            x.unique_id: (x.entity_id, x.device_id)
            for x in registry.entities.get_entries_for_config_entry_id(entry.entry_id)
        }

    original = ids(a)
    assert original and not original.keys() & ids(b).keys()
    assert await hass.config_entries.async_reload(a.entry_id)
    await hass.async_block_till_done()
    assert ids(a) == original

    async def call(service, **target):
        await hass.services.async_call(
            DOMAIN, service, {"tracking_number": "X", **target}, blocking=True
        )

    with pytest.raises(ServiceValidationError):
        await call("add_tracking")
    c = a.runtime_data.coordinator
    c.data = {}
    with patch(
        "custom_components.mail_and_packages.coordinator.UniversalTrackingShipper._enrich_with_17track",
        return_value=[{"number": "X", "status_code": 10}],
    ):
        for _ in range(2):
            await call("add_tracking", config_entry_id=a.entry_id)
    assert c.data["universal_packages"] == 1
    assert not b.runtime_data.coordinator._manual_tracking
    await call("remove_tracking", config_entry_id=a.entry_id)
    assert not c._manual_tracking and c.data["universal_packages"] == 0
    async with c.tracking_lock:
        unload = hass.async_create_task(hass.config_entries.async_unload(a.entry_id))
        await asyncio.sleep(0)
        assert not unload.done()
        pending = hass.async_create_task(
            call("remove_tracking", config_entry_id=a.entry_id)
        )
        await asyncio.sleep(0)
    assert await unload
    with pytest.raises(ServiceValidationError):
        await pending
    assert hass.services.has_service(DOMAIN, "add_tracking")
    assert await hass.config_entries.async_unload(b.entry_id)
    for service in ("add_tracking", "remove_tracking", "update_image"):
        assert not hass.services.has_service(DOMAIN, service)


async def test_calendar_timed_and_date_events(hass):
    """Test calendar timed and date events."""
    c = mailbox(hass)
    calendar = MailDeliveryCalendar(c.config_entry, c)
    now = datetime.now(UTC)
    tomorrow = now + timedelta(days=1)
    c.data = {
        "dhl_brief_letters": [
            {"date": "invalid"},
            {},
            {"date": tomorrow.strftime("%d.%m.%Y")},
            {"date": tomorrow.date().isoformat()},
        ],
        "universal_tracking_details": [
            {
                "estimated_delivery": tomorrow.isoformat(),
                "carrier": "dpd",
                "number": "123",
            },
            {"estimated_delivery": "invalid"},
            {"status": "Delivered"},
            {"estimated_delivery": 123},
        ],
        "amazon_packages": 2,
    }
    assert calendar.event.summary == "2 Amazon package(s)"
    events = await calendar.async_get_events(hass, now, now + timedelta(days=4))
    assert sorted(e.summary for e in events) == [
        "2 Amazon package(s)",
        "DHL Brief",
        "DHL Brief",
        "DPD 123",
    ]
    assert not await calendar.async_get_events(
        hass, now + timedelta(days=4), now + timedelta(days=5)
    )


async def test_health_no_mailbox_then_active(hass, integration_factory):
    """Test health no mailbox then active."""
    register = MagicMock()
    async_register(hass, register)
    register.async_register_info.assert_called_once_with(system_health_info)
    assert await system_health_info(hass) == {"configured_accounts": 0}
    entry = await integration_factory(FAKE_CONFIG_DATA)
    entry.runtime_data.coordinator.data = {"mail_updated": "sample"}
    assert await system_health_info(hass) == {
        "configured_accounts": 1,
        "last_scan_ok": True,
        "last_scan": "sample",
    }


async def test_scoped_repair(hass):
    """Test scoped repair."""
    first, second = mailbox(hass), mailbox(hass)
    entry = second.config_entry
    flow = await async_create_fix_flow(
        hass, second._issue_id("seventeen_track_auth_failed"), None
    )
    flow.hass = hass
    assert (await flow.async_step_init())["step_id"] == "reauth"
    assert (await flow.async_step_reauth({CONF_17TRACK_API_KEY: " "}))["errors"]
    with patch.object(
        hass.config_entries, "async_reload", new_callable=AsyncMock
    ) as reload_entry:
        await flow.async_step_reauth({CONF_17TRACK_API_KEY: " new "})
        reload_entry.assert_awaited_once_with(entry.entry_id)
    assert entry.data[CONF_17TRACK_API_KEY] == "new"
    assert CONF_17TRACK_API_KEY not in first.config_entry.data


async def test_tracking_cache_and_rate_limit(hass):
    """Deduplicate concurrent lookups, retry after backoff and reject foreign entries."""

    shipper = UniversalTrackingShipper(hass, {CONF_17TRACK_API_KEY: "synthetic"})
    client = MagicMock(auth_failed=False, rate_limited=False)
    client.register = AsyncMock()
    client.get_status_batch = AsyncMock(return_value={"X": {"status_code": 10}})
    with (
        patch(
            "custom_components.mail_and_packages.shippers.universal.SeventeenTrackClient",
            return_value=client,
        ),
        patch(
            "custom_components.mail_and_packages.shippers.universal.monotonic"
        ) as clock,
    ):
        clock.return_value = 1
        for _ in range(2):
            rows = await shipper._enrich_with_17track(["X", "X"], {"X": "dpd"})
            assert len(rows) == 1 and rows[0]["status_code"] == 10
        client.register.assert_awaited_once_with(["X"])
        client.rate_limited = True
        client.get_status_batch.return_value = {}
        clock.return_value = 62
        for _ in range(2):
            await shipper._enrich_with_17track(["X"], {"X": "dpd"})
        assert client.register.await_count == 2
        client.rate_limited = False
        client.auth_failed = True
        clock.return_value = 124
        await shipper._enrich_with_17track(["X"], {"X": "dpd"})
        assert shipper.auth_failed
        assert client.get_status_batch.await_count == 2
        clock.return_value = 185
        client.auth_failed = False
        client.get_status_batch.return_value = {"X": {"status_code": 40}}
        assert (await shipper._enrich_with_17track(["X"], {"X": "dpd"}))[0][
            "status_code"
        ] == 40
        assert shipper.verified


async def test_delivery_events_are_opt_in_and_count_only(hass):
    """No personal attributes or duplicate notifications on an unchanged refresh."""

    c = mailbox(hass)
    c.data = {"zpackages_delivered": 0, "zpackages_transit": 1}
    event = MailDeliveryEvent(c.config_entry, c)
    assert not event.entity_registry_enabled_default
    writes = []
    with (
        patch.object(event, "_trigger_event", wraps=event._trigger_event) as fire,
        patch.object(
            event,
            "async_write_ha_state",
            side_effect=lambda: writes.append(event.state_attributes["event_type"]),
        ),
    ):
        c.data = {"zpackages_delivered": 1, "zpackages_transit": 2, "secret": "omit"}
        event._handle_coordinator_update()
        event._handle_coordinator_update()
        assert writes[:2] == ["package_delivered", "new_package_in_transit"]
        assert fire.call_count == 2
        assert fire.call_args_list[0].args == (
            "package_delivered",
            {"schema_version": 1, "total": 1, "new": 1},
        )
        assert fire.call_args_list[1].args == (
            "new_package_in_transit",
            {"schema_version": 1, "total": 2, "new": 1},
        )
