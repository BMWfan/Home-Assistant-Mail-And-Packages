"""Regression tests for existing carrier notification formats from upstream."""

import re
from email import message_from_bytes
from email.message import EmailMessage
from unittest.mock import MagicMock

import pytest

from custom_components.mail_and_packages.const import SENSOR_DATA
from custom_components.mail_and_packages.shippers.generic import GenericShipper
from custom_components.mail_and_packages.utils.imap import (
    _FetchRecord,
    _query_matches_record,
)
from custom_components.mail_and_packages.utils.shipper import _find_tracking_in_subject


@pytest.mark.parametrize(
    ("carrier", "status", "sender", "subject", "tracking"),
    [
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
    record = _FetchRecord(sender, subject, {}, None)
    wrong_sender = _FetchRecord("sender@example.invalid", subject, {}, None)
    unrelated = _FetchRecord(sender, "Monthly newsletter", {}, None)
    for candidate in ("delivered", "delivering", "packages"):
        queries = shipper.collect_queries(
            account, "24-Dec-2026", [f"{carrier}_{candidate}"]
        )
        assert any(_query_matches_record(q, record) for q in queries) == (
            candidate == status
        )
        assert not any(_query_matches_record(q, wrong_sender) for q in queries)
        assert not any(_query_matches_record(q, unrelated) for q in queries)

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
