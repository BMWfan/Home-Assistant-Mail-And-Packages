"""Regression tests for existing carrier notification formats from upstream."""

import re
from email import message_from_bytes
from email.message import EmailMessage
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.mail_and_packages.const import (
    ATTR_COUNT,
    ATTR_TRACKING,
    SENSOR_DATA,
)
from custom_components.mail_and_packages.shippers.generic import GenericShipper
from custom_components.mail_and_packages.utils import imap
from custom_components.mail_and_packages.utils.shipper import _find_tracking_in_subject


@pytest.mark.parametrize(
    ("carrier", "status", "sender", "subject", "tracking"),
    [
        (
            "royal",
            "delivered",
            "no-reply@royalmail.com",
            "You have received your Royal Mail AB123456789GB",
            "AB123456789GB",
        ),
        (
            "royal",
            "delivering",
            "no-reply@royalmail.com",
            "Your package is on its way AB123456789GB",
            "AB123456789GB",
        ),
        (
            "purolator",
            "delivered",
            "NotificationService@purolator.com",
            "Purolator shipment ABC123456789: Your package has been delivered",
            "ABC123456789",
        ),
        (
            "purolator",
            "delivering",
            "NotificationService@purolator.com",
            "Purolator shipment ABC123456789: Your package is now out for delivery",
            "ABC123456789",
        ),
        (
            "purolator",
            "delivering",
            "NotificationService@purolator.com",
            "Purolator - Your shipment is on its way 123456789012",
            "123456789012",
        ),
        (
            "purolator",
            "delivered",
            "NotificationService@purolator.com",
            "Purolator - Your shipment is delivered 123456789012",
            "123456789012",
        ),
        (
            "purolator",
            "packages",
            "NotificationService@purolator.com",
            "Purolator - Your shipment has been picked up 123456789012",
            "123456789012",
        ),
        (
            "intelcom",
            "delivered",
            "notifications@ca.dragonflyinternational.com",
            "Hooray! Your package was delivered! INTLCMI123456789",
            "INTLCMI123456789",
        ),
        (
            "intelcom",
            "delivering",
            "notifications@ca.dragonflyinternational.com",
            "Your delivery is scheduled for today INTLCMI123456789",
            "INTLCMI123456789",
        ),
        (
            "intelcom",
            "delivering",
            "notifications@ca.dragonflyinternational.com",
            "Your package will be there in the next hour! INTLCMI123456789",
            "INTLCMI123456789",
        ),
        (
            "intelcom",
            "packages",
            "notifications@ca.dragonflyinternational.com",
            "Your package has been received! INTLCMI123456789",
            "INTLCMI123456789",
        ),
        (
            "intelcom",
            "delivered",
            "notifications@nl.dragonflyinternational.com",
            "We hebben je pakket bezorgd! AMZNL123456789012",
            "AMZNL123456789012",
        ),
        (
            "intelcom",
            "delivering",
            "notifications@intelcom.ca",
            "Your package is on the way! NSPRSO1234567890",
            "NSPRSO1234567890",
        ),
    ],
)
def test_carrier_notification_formats(hass, carrier, status, sender, subject, tracking):
    """Match the intended status, reject unrelated senders and other statuses."""
    shipper = GenericShipper(hass, {})
    account = MagicMock(host="imap.example.invalid")
    record = imap._FetchRecord(sender, subject, {}, None)
    wrong_sender = imap._FetchRecord("sender@example.invalid", subject, {}, None)
    unrelated = imap._FetchRecord(sender, "Monthly newsletter", {}, None)
    for candidate in ("delivered", "delivering", "packages"):
        queries = shipper.collect_queries(
            account, "24-Dec-2026", [f"{carrier}_{candidate}"]
        )
        assert any(imap._query_matches_record(q, record) for q in queries) == (
            candidate == status
        )
        assert not any(imap._query_matches_record(q, wrong_sender) for q in queries)
        assert not any(imap._query_matches_record(q, unrelated) for q in queries)

    message = EmailMessage()
    message["Subject"] = subject
    pattern = re.compile(SENSOR_DATA[f"{carrier}_tracking"]["pattern"][0])
    assert _find_tracking_in_subject(message, pattern) == tracking


@pytest.mark.parametrize("value", ["ABC12345678", "1234567890123456", "ABCD123456789"])
def test_purolator_rejects_partial_tracking_ids(value):
    """Do not extract a valid-looking substring from an invalid identifier."""
    message = EmailMessage()
    message["Subject"] = value
    pattern = re.compile(SENSOR_DATA["purolator_tracking"]["pattern"][0])
    assert _find_tracking_in_subject(message, pattern) is None


@pytest.mark.parametrize("tracking", ["ABC123456789", "123456789012"])
def test_purolator_encoded_subject_tracking(tracking):
    """Preserve extraction from raw RFC2047 Q-encoded bilingual subjects."""
    raw = (
        f"Subject: =?UTF-8?Q?Purolator_shipment_{tracking}:_?=\r\n"
        " =?UTF-8?Q?Votre_colis_a_=C3=A9t=C3=A9_livr=C3=A9?=\r\n\r\n"
    )
    message = message_from_bytes(raw.encode("ascii"))
    pattern = re.compile(SENSOR_DATA["purolator_tracking"]["pattern"][0])
    assert _find_tracking_in_subject(message, pattern) == tracking


@pytest.mark.parametrize(
    ("subject", "expected"),
    [
        ("=?UTF-8?B?QUJDMTIzNDU2Nzg5?=", "ABC123456789"),
        ("=?UTF-8?Q?ABC123?=\r\n =?UTF-8?Q?456789?=", "ABC123456789"),
        ("=?X-unknown?Q?ABC123456789?=", "ABC123456789"),
        ("=?UTF-8?B?A?=", None),
    ],
)
def test_tracking_decodes_mime_subject(subject, expected):
    """Match decoded base64 or split IDs and tolerate malformed encoding."""
    msg = message_from_bytes(f"Subject: {subject}\r\n\r\n".encode("ascii"))
    pattern = re.compile(SENSOR_DATA["purolator_tracking"]["pattern"][0])
    assert _find_tracking_in_subject(msg, pattern) == expected


def test_generic_mixed_mime_subject(hass):
    """Local validation sees all decoded chunks and unfolded whitespace."""
    raw = (
        b"Subject: =?UTF-8?Q?Votre_colis?=\r\n"
        b"  You have received your Royal Mail AB123456789GB\r\n\r\n"
    )
    shipper = GenericShipper(hass, {})
    assert shipper._decode_subject(raw) == (
        "Votre colis You have received your Royal Mail AB123456789GB"
    )
    assert shipper._decode_subject(b"Subject: =?UTF-8?B?A?=\r\n\r\n") is None
    assert imap._decode_mime_header("=?UTF-8?B?A?=") == ""


@pytest.mark.parametrize(
    ("status", "subject", "body", "tracking", "expected"),
    [
        (
            "delivering",
            "Package AB123456789012345 is out for delivery",
            "Your package is out for delivery. Your package is out for delivery.",
            "AB123456789012345",
            1,
        ),
        (
            "delivered",
            "Package 12345678901234567890 has been delivered",
            "Your package has been delivered.",
            "12345678901234567890",
            1,
        ),
        (
            "delivering",
            "Your package is on the way 1234567890123",
            "Your package is on the way.",
            "1234567890123",
            1,
        ),
        (
            "delivered",
            "Package delivered AB123456789GB",
            "Your package was delivered.",
            "AB123456789GB",
            1,
        ),
        (
            "delivering",
            "Package 1234567890123 is out for delivery",
            "Monthly newsletter.",
            "1234567890123",
            0,
        ),
        (
            "delivering",
            "Package 1234567890123 is in local transit",
            "Your package is in local transit.",
            "1234567890123",
            0,
        ),
    ],
)
@pytest.mark.asyncio
async def test_aliexpress_notification(hass, status, subject, body, tracking, expected):
    """Run actual subject/body checking and deduplication on synthetic mail."""
    shipper = GenericShipper(hass, {})
    account = MagicMock(host="imap.example.invalid")
    sensor = f"aliexpress_{status}"
    sender = "transaction@notice.aliexpress.com"
    msg = EmailMessage()
    msg["From"] = sender
    msg["Subject"] = subject
    msg.set_content(body)
    cache = AsyncMock()
    cache.fetch.return_value = ("OK", [msg.as_bytes()])
    queries = shipper.collect_queries(account, "24-Dec-2026", [sensor])
    record = imap._FetchRecord(sender, subject, {}, None)
    wrong_sender = imap._FetchRecord("sender@example.invalid", subject, {}, None)
    matches = any(imap._query_matches_record(q, record) for q in queries)
    assert not any(imap._query_matches_record(q, wrong_sender) for q in queries)
    with patch(
        "custom_components.mail_and_packages.shippers.generic.email_search",
        return_value=("OK", [b"1 1" if matches else b""]),
    ):
        result = await shipper.process(account, "24-Dec-2026", sensor, cache=cache)
    assert result[ATTR_COUNT] == expected
    assert result[ATTR_TRACKING] == ([tracking] if expected else [])


@pytest.mark.parametrize(
    "value", ["123456789012345678901", "XAB123456789012345", "12345678901234"]
)
def test_aliexpress_rejects_partial_tracking_ids(value):
    """Do not truncate a longer unrelated token into a tracking number."""
    msg = EmailMessage()
    msg["Subject"] = value
    pattern = re.compile(SENSOR_DATA["aliexpress_tracking"]["pattern"][0])
    assert _find_tracking_in_subject(msg, pattern) is None


@pytest.mark.parametrize(
    ("subject", "matched"),
    [
        (b"You have received your Royal\r\n Mail AB123456789GB", True),
        (
            b"=?UTF-8?Q?You_have_received_your_Royal?=\r\n Mail AB123456789GB",
            True,
        ),
        (b"You have received your\r\n\tmonthly newsletter", False),
        (b"=?UTF-8?B?A?=", False),
    ],
)
@pytest.mark.asyncio
async def test_royal_folded_fetch_and_local_validation(hass, subject, matched):
    """The batch classifier and per-message verification agree on folded mail."""
    raw = b"From: no-reply@royalmail.com\r\nSubject: " + subject + b"\r\n\r\n"
    fetch_line = (
        '1 FETCH (UID 42 INTERNALDATE "24-Dec-2026 12:00:00 +0000" '
        f"BODY[HEADER.FIELDS (FROM SUBJECT)] {{{len(raw)}}}"
    ).encode("ascii")
    records = imap._parse_fetch_records([fetch_line, raw, b")"])
    shipper = GenericShipper(hass, {})
    account = MagicMock(host="imap.example.invalid")
    queries = shipper.collect_queries(account, "24-Dec-2026", ["royal_delivered"])
    classified = any(imap._query_matches_record(q, records[b"42"]) for q in queries)
    assert classified == matched

    cache = AsyncMock()
    cache.fetch.return_value = ("OK", [raw])
    verified = await shipper._verify_matched_subjects(
        account,
        [b"42"],
        "royal_delivered",
        SENSOR_DATA["royal_delivered"]["subject"],
        cache,
    )
    assert verified == ([b"42"] if matched else [])
