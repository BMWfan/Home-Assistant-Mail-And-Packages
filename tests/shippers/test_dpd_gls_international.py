"""Tests for DPD France, DPD UK and GLS France carrier support."""

from unittest.mock import patch

import pytest

from custom_components.mail_and_packages.const import ATTR_COUNT, ATTR_TRACKING
from custom_components.mail_and_packages.shippers.generic import GenericShipper


@pytest.mark.asyncio
async def test_dpd_fr_delivering(hass, mock_imap_dpd_fr_delivering):
    """Test DPD France delivering email parsing."""
    shipper = GenericShipper(
        hass, {"image_path": "test/path/dpd_fr/", "image_name": "test.jpg"}
    )

    with patch("custom_components.mail_and_packages.shippers.generic.Path.mkdir"):
        result = await shipper.process(
            mock_imap_dpd_fr_delivering, "today", "dpd_fr_delivering"
        )

    assert result[ATTR_COUNT] == 1
    assert "05085100012345" in result[ATTR_TRACKING]


@pytest.mark.asyncio
async def test_dpd_fr_delivered(hass, mock_imap_dpd_fr_delivered):
    """Test DPD France delivered email parsing."""
    shipper = GenericShipper(
        hass, {"image_path": "test/path/dpd_fr/", "image_name": "test.jpg"}
    )

    with patch("custom_components.mail_and_packages.shippers.generic.Path.mkdir"):
        result = await shipper.process(
            mock_imap_dpd_fr_delivered, "today", "dpd_fr_delivered"
        )

    assert result[ATTR_COUNT] == 1
    assert "05085100012345" in result[ATTR_TRACKING]


@pytest.mark.asyncio
async def test_dpd_uk_delivering(hass, mock_imap_dpd_uk_delivering):
    """Test DPD UK delivering email parsing."""
    shipper = GenericShipper(
        hass, {"image_path": "test/path/dpd_uk/", "image_name": "test.jpg"}
    )

    with patch("custom_components.mail_and_packages.shippers.generic.Path.mkdir"):
        result = await shipper.process(
            mock_imap_dpd_uk_delivering, "today", "dpd_uk_delivering"
        )

    assert result[ATTR_COUNT] == 1
    assert "15085903012345" in result[ATTR_TRACKING]


@pytest.mark.asyncio
async def test_dpd_uk_delivered(hass, mock_imap_dpd_uk_delivered):
    """Test DPD UK delivered email parsing."""
    shipper = GenericShipper(
        hass, {"image_path": "test/path/dpd_uk/", "image_name": "test.jpg"}
    )

    with patch("custom_components.mail_and_packages.shippers.generic.Path.mkdir"):
        result = await shipper.process(
            mock_imap_dpd_uk_delivered, "today", "dpd_uk_delivered"
        )

    assert result[ATTR_COUNT] == 1
    assert "15085903012345" in result[ATTR_TRACKING]


@pytest.mark.asyncio
async def test_gls_fr_delivering(hass, mock_imap_gls_fr_delivering):
    """Test GLS France delivering email parsed via existing gls_delivering sensor."""
    shipper = GenericShipper(
        hass, {"image_path": "test/path/gls/", "image_name": "test.jpg"}
    )

    with patch("custom_components.mail_and_packages.shippers.generic.Path.mkdir"):
        result = await shipper.process(
            mock_imap_gls_fr_delivering, "today", "gls_delivering"
        )

    assert result[ATTR_COUNT] == 1
    assert "12345678901" in result[ATTR_TRACKING]


@pytest.mark.asyncio
async def test_gls_fr_delivered(hass, mock_imap_gls_fr_delivered):
    """Test GLS France delivered email parsed via existing gls_delivered sensor."""
    shipper = GenericShipper(
        hass, {"image_path": "test/path/gls/", "image_name": "test.jpg"}
    )

    with patch("custom_components.mail_and_packages.shippers.generic.Path.mkdir"):
        result = await shipper.process(
            mock_imap_gls_fr_delivered, "today", "gls_delivered"
        )

    assert result[ATTR_COUNT] == 1
    assert "12345678901" in result[ATTR_TRACKING]


def test_dpd_fr_handles_sensor():
    """Test GenericShipper recognizes DPD FR sensor types."""
    assert GenericShipper.handles_sensor("dpd_fr_delivering") is True
    assert GenericShipper.handles_sensor("dpd_fr_delivered") is True
    assert GenericShipper.handles_sensor("dpd_fr_packages") is True


def test_dpd_uk_handles_sensor():
    """Test GenericShipper recognizes DPD UK sensor types."""
    assert GenericShipper.handles_sensor("dpd_uk_delivering") is True
    assert GenericShipper.handles_sensor("dpd_uk_delivered") is True
    assert GenericShipper.handles_sensor("dpd_uk_packages") is True


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("subject", "tracking", "expected"),
    [
        ("Your order will be delivered today between 10 and 11", "", 1),
        ("Your order will be delivered today between 10 and 11", "15085903012345", 1),
        ("Your order will be delivered tomorrow between 10 and 11", "", 0),
    ],
)
async def test_dpd_uk_slot(hass, mock_imap, subject, tracking, expected):
    """Use today's window for slot mail without weakening legacy body checks."""
    shipper = GenericShipper(hass, {})
    queries = shipper.collect_queries(
        mock_imap, "today", ["dpd_uk_delivering"], "earlier"
    )
    legacy, slot = sorted(queries, key=lambda query: query.since_date)
    assert legacy.since_date == "earlier"
    assert slot.since_date == "today"
    assert set(slot.addresses) == {"yourorder@dpd.co.uk", "yourdelivery@dpd.co.uk"}
    assert slot.subjects == ("order will be delivered today between",)
    module = "custom_components.mail_and_packages.shippers.generic"
    with (
        patch(
            f"{module}.email_search", side_effect=[("OK", [b""]), ("OK", [b"1 1"])]
        ) as search,
        patch(
            f"{module}.email_fetch_headers",
            return_value=("OK", [f"Subject: {subject}\n\n".encode()]),
        ),
        patch(
            "custom_components.mail_and_packages.utils.shipper.email_fetch",
            return_value=("OK", [f"Subject: {subject}\n\n{tracking}".encode()]),
        ),
    ):
        result = await shipper.process(
            mock_imap, "today", "dpd_uk_delivering", since_date="earlier"
        )
    first, second = [call.kwargs for call in search.call_args_list]
    assert first["date"] == "earlier"
    assert "parcel number" in first["body"]
    assert second["date"] == "today"
    assert tuple(second["address"]) == slot.addresses
    assert tuple(second["subject"]) == slot.subjects
    assert not second["body"]
    assert result[ATTR_COUNT] == expected
    assert result[ATTR_TRACKING] == ([tracking] if tracking else [])


async def test_dpd_slot_overlapping_search(hass, mock_imap):
    """The same untracked forwarded message must count only once."""
    shipper = GenericShipper(hass, {})
    with (
        patch.object(
            shipper, "_search_for_emails", return_value=(1, [b"folder/5"], False)
        ),
        patch.object(shipper, "_process_tracking_numbers", return_value=[]),
    ):
        result = await shipper.process(mock_imap, "today", "dpd_uk_delivering")
    assert result[ATTR_COUNT] == 1
