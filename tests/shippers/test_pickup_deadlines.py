"""Exercise pickup parsing, failed IMAP responses and sensor lifecycle boundaries."""

import datetime as dt
import threading
from email.message import EmailMessage
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.const import CONF_HOST
from pytest_homeassistant.common import MockConfigEntry

from custom_components.mail_and_packages.const import DOMAIN, SENSOR_TYPES
from custom_components.mail_and_packages.sensor import PackagesSensor
from custom_components.mail_and_packages.shippers.generic import GenericShipper
from custom_components.mail_and_packages.utils.pickup_deadline import (
    _message_deadlines,
    extract_deadlines,
    parse_deadline,
)

WAYBILL = "123456789012345678901234"
PATTERN = r"\d{24}"


def pickup_message(date="Thu, 3 Dec 2026 08:00:00 +0100", text=None):
    """Build a synthetic multipart notification with irrelevant MIME parts."""
    msg = EmailMessage()
    if date is not None:
        msg["Date"] = date
    msg.set_content("")
    msg.add_alternative(
        text or f"<p>{WAYBILL} Odbierz do 04.12 10:30</p>", subtype="html"
    )
    msg.add_attachment(b"image", maintype="image", subtype="png")
    return msg.as_bytes()


@pytest.mark.asyncio
@pytest.mark.parametrize("cached", [True, False])
async def test_extract_deadlines_cache_and_scalar(hass, cached):
    """Decode MIME on a worker and support both fetch paths without duplicate IDs."""
    await hass.config.async_set_time_zone("Europe/Warsaw")
    raw = pickup_message()
    cache = (
        MagicMock(fetch=AsyncMock(return_value=("OK", [b")", raw, 3])))
        if cached
        else None
    )
    with patch(
        "custom_components.mail_and_packages.utils.pickup_deadline.email_fetch",
        new_callable=AsyncMock,
        return_value=("OK", [raw]),
    ) as fetch:
        result = await extract_deadlines(None, [b"1 2"], PATTERN, cache)
    assert result == {WAYBILL: "2026-12-04T10:30:00+01:00"}
    assert (cache.fetch if cached else fetch).await_count == 2
    if cached:
        fetch.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "response",
    [None, (), ("OK",), ("OK", None), ("OK", []), ("NO", [b"bad"]), ("BAD", [b"bad"])],
)
async def test_invalid_fetch_responses_are_ignored(response):
    """Network/protocol failure must not crash the entire mailbox scan."""
    cache = MagicMock(fetch=AsyncMock(return_value=response))
    assert await extract_deadlines(None, [b"1"], PATTERN, cache) == {}


@pytest.mark.asyncio
async def test_html_parser_runs_off_event_loop():
    """The worker processes MIME, BeautifulSoup and dates together."""
    main_thread = threading.get_ident()
    threads = []

    def parse(raw, pattern):
        threads.append(threading.get_ident())
        return {}

    cache = MagicMock(fetch=AsyncMock(return_value=("OK", [b"payload"])))
    with patch(
        "custom_components.mail_and_packages.utils.pickup_deadline._message_deadlines",
        side_effect=parse,
    ):
        await extract_deadlines(None, [b"1"], PATTERN, cache)
    assert threads and threads[0] != main_thread


@pytest.mark.parametrize("date", [None, "not-a-date", "Thu, 3 Dec 2026 08:00:00"])
def test_missing_invalid_or_naive_message_date(date):
    """Do not invent a timezone or timestamp without a valid email date."""
    assert _message_deadlines(pickup_message(date=date), PATTERN) == {}


@pytest.mark.parametrize(
    "text", ["Odbierz do 04.12 10:30", f"{WAYBILL} 3 dni roboczych", ""]
)
def test_missing_waybill_or_absolute_deadline(text):
    """An unrelated message or vague retention notice cannot supply a deadline."""
    raw = pickup_message(text=text or "<p></p>")
    assert _message_deadlines(raw, PATTERN) == {}


def test_empty_mime_payload_and_invalid_calendar_date():
    """Empty parts and impossible dates remain unknown."""
    raw = b"Date: Thu, 3 Dec 2026 08:00:00 +0100\r\nContent-Type: text/plain\r\n\r\n"
    assert _message_deadlines(raw, PATTERN) == {}
    assert (
        parse_deadline(
            "Odbierz do 31.02.2027 10:00", dt.datetime(2026, 12, 3, tzinfo=dt.UTC)
        )
        is None
    )


@pytest.mark.asyncio
async def test_ready_sensor_extracts_deadlines_only_for_ready(hass):
    """The generic adapter returns dates under the carrier-specific key."""
    shipper = GenericShipper(hass, {})
    with patch(
        "custom_components.mail_and_packages.shippers.generic.extract_deadlines",
        new_callable=AsyncMock,
        return_value={WAYBILL: "2026-12-04T10:30:00+01:00"},
    ) as extract:
        result = await shipper._ready_deadlines("inpost_pl_ready", None, [b"1"], None)
        assert result["inpost_pl_ready_deadlines"][WAYBILL].endswith("+01:00")
        assert (
            await shipper._ready_deadlines("inpost_pl_delivering", None, [], None) == {}
        )
    extract.assert_awaited_once()


def test_deadline_year_rollover_and_multiple_parcels():
    """Only attach deadlines that identify one package."""
    sent = dt.datetime(2026, 12, 30, tzinfo=dt.UTC)
    assert (
        parse_deadline("Odbierz do 02 sty 13:15", sent) == "2027-01-02T13:15:00+00:00"
    )
    assert (
        _message_deadlines(
            pickup_message(text=f"{WAYBILL} {'9' * 24} Odbierz do 04.12 10:30"), PATTERN
        )
        == {}
    )


async def test_ready_message_batch(hass, mock_imap):
    """Match the ready notification across midnight without marking it collected."""
    shipper = GenericShipper(hass, {})
    raw = pickup_message()
    cache = MagicMock(fetch=AsyncMock(return_value=("OK", [raw])))
    subject = b"Subject: InPost - Paczka umieszczona w Paczkomacie\r\n\r\n"
    cache.fetch.side_effect = lambda uid, parts: (
        "OK",
        [raw if parts == "(RFC822)" else subject],
    )
    module = "custom_components.mail_and_packages.shippers.generic"
    with patch(f"{module}.email_search", return_value=("OK", [b"1"])) as search:
        data = await shipper.process_batch(
            mock_imap,
            "today",
            ["inpost_pl_ready", "inpost_pl_delivered"],
            cache,
            "earlier",
        )
    assert search.call_args_list[0].kwargs["date"] == "earlier"
    assert data["inpost_pl_delivered"] == 0
    assert data["inpost_pl_ready"] == 1
    assert data["_tracking_details"]["inpost_pl_ready"] == [WAYBILL]
    assert WAYBILL in data["inpost_pl_ready_deadlines"]


@pytest.mark.parametrize("key", ["inpost_pl_ready", "zpackages_ready"])
async def test_ready_attributes(hass, key):
    """Publish deadlines on both ready entities and keep the original tracking key."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_HOST: "example.test"})
    coord = MagicMock()
    deadline = dt.datetime.now(dt.UTC) + dt.timedelta(hours=3)
    coord.data = {
        "inpost_pl_ready_tracking": [WAYBILL],
        "inpost_pl_ready_deadlines": {WAYBILL: deadline.isoformat()},
    }
    sensor = PackagesSensor(entry, SENSOR_TYPES[key], coord)
    attrs = sensor.extra_state_attributes
    assert attrs["tracking_#"] == [WAYBILL]
    assert attrs["pickup_hours_remaining"] == 3
    assert attrs["next_pickup_deadline"] == deadline.isoformat()
