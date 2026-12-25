"""Mailbox-specific carrier rule tests."""

from unittest.mock import patch

import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.mail_and_packages.const import DOMAIN, SENSOR_DATA
from custom_components.mail_and_packages.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.mail_and_packages.search_rules import (
    CONF_SEARCH_RULES,
    sensor_config,
)
from custom_components.mail_and_packages.shippers.generic import GenericShipper

SENSOR = "ups_delivering"
RULE = {
    "email": ["notice@example.org"],
    "subject": ["Zustellung für Sie"],
    "body": ["Box [7]"],
}


async def test_rules_options(hass):
    """Edit and clear one rule while preserving other options and secrets."""
    entry = MockConfigEntry(
        domain=DOMAIN, data={"username": "test"}, options={"other": True}
    )
    entry.add_to_hass(hass)
    manager = hass.config_entries.options
    with patch.object(hass.config_entries, "async_reload"):
        for edit in (True, False):
            form = await manager.async_init(entry.entry_id)
            flow = form["flow_id"]
            form = await manager.async_configure(flow, {"sensor": SENSOR})
            assert form["step_id"] == "edit"
            if edit:
                for bad in (
                    {"email": ["not-an-address"]},
                    {"subject": ["a\r\nb"]},
                    {"body": ["a" * 161]},
                ):
                    error = await manager.async_configure(flow, bad)
                    assert error["errors"] == {"base": "invalid_rule"}
            result = await manager.async_configure(
                flow, RULE if edit else {"email": [], "body": [], "subject": []}
            )
            assert result["type"] == "create_entry"
            assert entry.options["other"] is True
            assert entry.data == {"username": "test"}
            if edit:
                assert entry.options[CONF_SEARCH_RULES] == {SENSOR: RULE}
                diag = await async_get_config_entry_diagnostics(hass, entry)
                assert diag["config"]["options"][CONF_SEARCH_RULES] == "**REDACTED**"
            else:
                assert CONF_SEARCH_RULES not in entry.options


@pytest.mark.parametrize(("body", "count"), [("Box [7] Box [7]", 1), ("Box 7", 0)])
async def test_mailbox_rule(hass, mock_imap, body, count):
    """Match literal text once and use the same search for prefetch and live scans."""
    config = {CONF_SEARCH_RULES: {SENSOR: RULE}}
    shipper = GenericShipper(hass, config)
    (query,) = shipper.collect_queries(mock_imap, "today", [SENSOR])
    assert "notice@example.org" in query.addresses
    assert "mcinfo@ups.com" in query.addresses
    assert not query.subjects
    assert "notice@example.org" not in sensor_config({}, SENSOR)["email"]
    assert set(SENSOR_DATA[SENSOR]["subject"]) <= set(
        sensor_config(config, SENSOR)["subject"]
    )
    module = "custom_components.mail_and_packages"
    with (
        patch(
            f"{module}.shippers.generic.email_search", return_value=("OK", [b"1"])
        ) as search,
        patch(
            f"{module}.shippers.generic.email_fetch_headers",
            return_value=(
                "OK",
                [b"Subject: =?utf-8?q?Zustellung_f=C3=BCr_Sie?=\r\n\r\n"],
            ),
        ),
        patch(
            f"{module}.utils.email.email_fetch",
            return_value=("OK", [f"Subject: test\n\n{body}".encode()]),
        ),
        patch(f"{module}.utils.shipper.email_fetch", return_value=("OK", [])),
    ):
        result = await shipper.process(mock_imap, "today", SENSOR)
    assert result["count"] == count
    assert tuple(search.call_args.kwargs["address"]) == query.addresses
    assert not search.call_args.kwargs["body"]
    assert not search.call_args.kwargs["subject"]
