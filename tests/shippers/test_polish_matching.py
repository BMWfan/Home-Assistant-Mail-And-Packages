"""Synthetic regressions for Polish carrier notifications."""

from datetime import date
from email.header import Header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from unittest.mock import AsyncMock, patch

import pytest

from custom_components.mail_and_packages.const import (
    ATTR_COUNT,
    CONF_FORWARDING_HEADER,
    SENSOR_DATA,
)
from custom_components.mail_and_packages.shippers.generic import GenericShipper
from custom_components.mail_and_packages.utils.cache import EmailCache
from custom_components.mail_and_packages.utils.imap import (
    _FetchRecord,
    _query_matches_record,
    build_search,
)


@pytest.mark.parametrize(
    ("sensor", "subject"),
    [
        ("inpost_pl_delivered", "Potwierdzenie odbioru paczki"),
        ("inpost_pl_delivering", "Kurier InPost - Kod do odbioru Twojej paczki"),
        ("inpost_pl_delivered", "InPost - Paczka umieszczona w Paczkomacie"),
    ],
)
@pytest.mark.asyncio
async def test_inpost_new_and_existing_subjects(hass, sensor, subject):
    """Match decoded subjects without changing existing locker classification."""
    shipper = GenericShipper(hass, {})
    raw = f"Subject: {Header(subject, 'utf-8').encode()}\r\n\r\n".encode()
    with patch(
        "custom_components.mail_and_packages.shippers.generic.email_fetch_headers",
        side_effect=[("OK", [raw]), ("OK", [b"Subject: Newsletter"])],
    ):
        result = await shipper._verify_matched_subjects(
            AsyncMock(), [b"1", b"2"], sensor, SENSOR_DATA[sensor]["subject"]
        )
    assert result == [b"1"]


@pytest.mark.parametrize("header", ["", "X-Original-From"])
@pytest.mark.parametrize("stage", ["delivered", "delivering"])
@pytest.mark.asyncio
async def test_dpd_query_cache_and_local_subjects(hass, header, stage):
    """Broad prefetch and normal search use the same sender/date/header key."""
    sensor = f"dpd_com_pl_{stage}"
    config = SENSOR_DATA[sensor]
    account = AsyncMock()
    shipper = GenericShipper(hass, {CONF_FORWARDING_HEADER: header})
    # Two dates verify the delivered reset window as well as extended tracking.
    specs = shipper.collect_queries(
        account, "25-Dec-2026", [sensor], since_date="24-Dec-2026"
    )
    with patch(
        "custom_components.mail_and_packages.shippers.generic.email_search",
        return_value=("OK", [None]),
    ) as search:
        await shipper.process(account, "25-Dec-2026", sensor, since_date="24-Dec-2026")
    assert len(specs) == search.await_count == (2 if stage == "delivered" else 1)
    for spec, call in zip(specs, search.call_args_list, strict=True):
        args = call.kwargs
        assert args["address"] == config["email"]
        assert args["subject"] == []
        assert args["body"] == config.get("body", "")
        assert args["header"] == header
        assert not spec.subjects
        # email_search deliberately skips server-side body filters >2 entries.
        _, expected_key = build_search(
            args["address"], args["date"], args["subject"], header=header
        )
        assert spec.query == expected_key


def _notification(subject: str, body: str) -> bytes:
    """Construct synthetic MIME alternatives, not mailbox data."""
    msg = MIMEMultipart("alternative")
    msg["Subject"] = Header(subject, "utf-8")
    msg.attach(MIMEText(body, "plain", "utf-8"))
    msg.attach(MIMEText(f"<p>{body}</p>", "html", "utf-8"))
    return msg.as_bytes()


@pytest.mark.parametrize(
    ("stage", "subject", "body", "other_body"),
    [
        ("delivering", "Bezpieczne doręczenie", "Dziś doręczymy", "Tomorrow"),
        (
            "delivering",
            "przesyłka została nadana",
            "Dziś doręczamy DPD Polska",
            "Unknown sender content",
        ),
        ("delivered", "DPD Polska - doręczone!", "Delivered", "Delivered"),
    ],
)
@pytest.mark.asyncio
async def test_dpd_polish_subject_body_and_duplicate_alternatives(
    hass, stage, subject, body, other_body
):
    """Subject and applicable body checks reject unrelated mail; count once."""
    account = AsyncMock()
    cache = EmailCache(account)
    cache._cache_rfc822["1"] = ("OK", [_notification(subject, body)])
    cache._cache_rfc822["2"] = ("OK", [_notification("Newsletter", body)])
    cache._cache_rfc822["3"] = ("OK", [_notification(subject, other_body)])
    shipper = GenericShipper(hass, {})
    sensor = f"dpd_com_pl_{stage}"
    specs = shipper.collect_queries(account, "25-Dec-2026", [sensor])
    account._folders = ["INBOX"]
    account._search_cache = {("INBOX", specs[0].query): [b"1", b"2", b"3"]}
    result = await shipper.process(account, "25-Dec-2026", sensor, cache)
    assert result[ATTR_COUNT] == (2 if stage == "delivered" else 1)
    account.fetch.assert_not_awaited()
    account.search.assert_not_awaited()


def test_dpd_query_prefetch_rejects_wrong_sender_and_old_date(hass):
    """Broad prefetch never removes sender or date restrictions."""
    shipper = GenericShipper(hass, {})
    spec = shipper.collect_queries(
        AsyncMock(), "25-Dec-2026", ["dpd_com_pl_delivering"]
    )[0]
    sender = SENSOR_DATA["dpd_com_pl_delivering"]["email"][0]
    assert _query_matches_record(
        spec, _FetchRecord(sender, "Newsletter", {}, date(2026, 12, 25))
    )
    assert not _query_matches_record(
        spec,
        _FetchRecord("other@example.invalid", "Newsletter", {}, date(2026, 12, 25)),
    )
    assert not _query_matches_record(
        spec, _FetchRecord(sender, "Newsletter", {}, date(2026, 12, 23))
    )


def test_normal_forwarded_subject_keeps_exact_prefetch_header_key(hass):
    """The header keyword is also correct for unchanged non-local rules."""
    header = "X-Original-From"
    shipper = GenericShipper(hass, {CONF_FORWARDING_HEADER: header})
    sensor = "ups_delivered"
    config = SENSOR_DATA[sensor]
    spec = shipper.collect_queries(AsyncMock(), "25-Dec-2026", [sensor])[0]
    _, expected = build_search(
        config["email"], "25-Dec-2026", config["subject"][:10], header=header
    )
    assert spec.query == expected
    assert spec.subjects == tuple(config["subject"][:10])
