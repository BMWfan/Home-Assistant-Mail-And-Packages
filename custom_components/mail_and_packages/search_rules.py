"""Per-mailbox extensions for generic carrier searches."""

from __future__ import annotations

import re

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector

from .const import (
    ATTR_BODY,
    ATTR_BODY_COUNT,
    ATTR_EMAIL,
    ATTR_SUBJECT,
    SENSOR_DATA,
    SENSOR_TYPES,
)

CONF_SEARCH_RULES = "custom_search_rules"
_FIELDS = (ATTR_EMAIL, ATTR_SUBJECT, ATTR_BODY)
_MAX_TERMS = 10
_MAX_LENGTH = 160


def _normalize(values: list[str], field: str) -> list[str]:
    """Bound additions and keep user input out of IMAP command syntax."""
    result = []
    for value in values:
        if (
            not value.isprintable()
            or '"' in value
            or "\\" in value
            or len(value) > _MAX_LENGTH
        ):
            raise ValueError
        value = value.strip()
        if not value:
            continue
        if field == ATTR_EMAIL:
            value = value.lower()
            if not re.fullmatch(r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}", value):
                raise ValueError
        if value not in result:
            result.append(value)
    if len(result) > _MAX_TERMS:
        raise ValueError
    return result


def sensor_config(config: dict, sensor: str) -> dict:
    """Resolve the same rules for IMAP prefetch and message verification."""
    base = SENSOR_DATA.get(sensor, {})
    custom = config.get(CONF_SEARCH_RULES, {}).get(sensor)
    if not custom:
        return base
    merged = dict(base)
    for field, values in custom.items():
        defaults = base.get(field, [])
        if isinstance(defaults, str):
            defaults = [defaults]
        if field == ATTR_BODY:
            values = [re.escape(value) for value in values]
            merged["count_matched_mail_once"] = True
            merged["local_body"] = True
        if field == ATTR_SUBJECT:
            # Local matching also handles non-ASCII subjects on ASCII-only IMAP.
            merged["local_subject"] = True
        merged[field] = list(dict.fromkeys([*defaults, *values]))
    return merged


class SearchRulesFlow(config_entries.OptionsFlowWithReload):
    """Edit one sensor without touching account data or other sensors."""

    _sensor: str

    async def async_step_init(self, user_input=None):
        """Select a carrier sensor that uses generic message matching."""
        choices = {
            key: str(SENSOR_TYPES[key].name)
            for key, rule in SENSOR_DATA.items()
            if key in SENSOR_TYPES
            and rule.get(ATTR_EMAIL)
            and not rule.get(ATTR_BODY_COUNT)
            and not key.startswith(("amazon_", "universal_"))
            and key not in {"usps_mail", "post_de_mail"}
        }
        if user_input and user_input.get("sensor") in choices:
            self._sensor = user_input["sensor"]
            return await self.async_step_edit()
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({vol.Required("sensor"): vol.In(choices)}),
        )

    async def async_step_edit(self, user_input=None):
        """Replace only this sensor's additions, or reset them when empty."""
        options = dict(self.config_entry.options)
        rules = dict(options.get(CONF_SEARCH_RULES, {}))
        errors = {}
        if user_input is not None:
            try:
                additions = {
                    key: _normalize(user_input.get(key, []), key) for key in _FIELDS
                }
            except ValueError:
                errors["base"] = "invalid_rule"
            else:
                rules.pop(self._sensor, None)
                if any(additions.values()):
                    rules[self._sensor] = {k: v for k, v in additions.items() if v}
                if rules:
                    options[CONF_SEARCH_RULES] = rules
                else:
                    options.pop(CONF_SEARCH_RULES, None)
                return self.async_create_entry(title="", data=options)
        current = user_input if user_input is not None else rules.get(self._sensor, {})
        return self.async_show_form(
            step_id="edit",
            description_placeholders={"sensor": str(SENSOR_TYPES[self._sensor].name)},
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        key, default=current.get(key, [])
                    ): selector.TextSelector(selector.TextSelectorConfig(multiple=True))
                    for key in _FIELDS
                }
            ),
        )
