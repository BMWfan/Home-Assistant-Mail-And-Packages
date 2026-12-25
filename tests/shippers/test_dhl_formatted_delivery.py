"""Synthetic regressions for formatted DHL delivery-day notices."""

from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from unittest.mock import AsyncMock, patch

import pytest

from custom_components.mail_and_packages.const import ATTR_COUNT, ATTR_TRACKING
from custom_components.mail_and_packages.shippers.generic import GenericShipper
from custom_components.mail_and_packages.utils.cache import EmailCache


@pytest.mark.parametrize(
    ("body", "subtype", "expected"),
    [
        ("Die Sendung wird Ihnen heute zugestellt.", "plain", 1),
        ("Die Sendung wird Ihnen <b>heute</b> zugestellt.", "html", 1),
        ("Die Sendung wird Ihnen **heute** zugestellt.", "plain", 1),
        ("Die Sendung wird Ihnen&nbsp;<strong>heute</strong> zugestellt.", "html", 1),
        ("Die Sendung wird Ihnen <b>morgen</b> zugestellt.", "html", 0),
        ("Die Sendung wird Ihnen morgen zugestellt.", "plain", 0),
        ("Die Sendung wird Ihnen heutzutage zugestellt.", "plain", 0),
        ("Die Sendung wird Ihnen " + "*" * 5000 + "morgen.", "plain", 0),
    ],
)
@pytest.mark.asyncio
async def test_dhl_delivery_day_formatted_body(hass, body, subtype, expected):
    """Formatting must not prevent a match or double-count an untracked notice."""
    account = AsyncMock()
    cache = EmailCache(account)
    msg = MIMEText(body, subtype, "utf-8")
    msg["Subject"] = "DHL On Demand Delivery"
    cache._cache_rfc822["1"] = ("OK", [msg.as_bytes()])
    shipper = GenericShipper(hass, {})
    with patch(
        "custom_components.mail_and_packages.shippers.generic.email_search",
        return_value=("OK", [b"1"]),
    ):
        result = await shipper.process(account, "25-Dec-2026", "dhl_delivering", cache)
    assert result[ATTR_COUNT] == expected
    assert result[ATTR_TRACKING] == []


@pytest.mark.asyncio
async def test_dhl_delivery_day_formatted_body_keeps_tracking(hass):
    """A synthetic DHL tracking identifier survives the formatted body match."""
    account = AsyncMock()
    cache = EmailCache(account)
    tracking = "00340000000000000001"
    msg = MIMEText(
        f"<p>Die Sendung wird Ihnen <strong>heute</strong> zugestellt.</p>"
        f"<p>Sendungsnummer: {tracking}</p>",
        "html",
        "utf-8",
    )
    msg["Subject"] = "DHL On Demand Delivery"
    cache._cache_rfc822["1"] = ("OK", [msg.as_bytes()])
    shipper = GenericShipper(hass, {})
    with patch(
        "custom_components.mail_and_packages.shippers.generic.email_search",
        return_value=("OK", [b"1"]),
    ):
        result = await shipper.process(account, "25-Dec-2026", "dhl_delivering", cache)
    assert result[ATTR_COUNT] == 1
    assert result[ATTR_TRACKING] == [tracking]


@pytest.mark.parametrize("emails", [1, 2])
@pytest.mark.asyncio
async def test_dhl_multipart_alternatives_count_once_per_notification(hass, emails):
    """The same delivery notice in two alternatives counts once, not twice."""
    account = AsyncMock()
    cache = EmailCache(account)
    for index in range(1, emails + 1):
        message = MIMEMultipart("alternative")
        message["Subject"] = "DHL On Demand Delivery"
        message.attach(MIMEText("Die Sendung wird Ihnen heute zugestellt.", "plain"))
        message.attach(
            MIMEText("Die Sendung wird Ihnen <b>heute</b> zugestellt.", "html")
        )
        cache._cache_rfc822[str(index)] = ("OK", [message.as_bytes()])
    ids = b" ".join(str(index).encode() for index in range(1, emails + 1))
    shipper = GenericShipper(hass, {})
    with patch(
        "custom_components.mail_and_packages.shippers.generic.email_search",
        return_value=("OK", [ids]),
    ):
        result = await shipper.process(account, "25-Dec-2026", "dhl_delivering", cache)
    assert result[ATTR_COUNT] == emails
    assert result[ATTR_TRACKING] == []
