"""Based on @skalavala work.

https://blog.kalavala.net/usps/homeassistant/mqtt/2018/01/12/usps.html
Configuration code contribution from @firstof9 https://github.com/firstof9/
"""

import datetime
import logging
from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import MailAndPackagesConfigEntry
from .const import (
    AMAZON_DELIVERED,
    AMAZON_DELIVERED_ORDERS,
    AMAZON_EXCEPTION,
    AMAZON_EXCEPTION_ORDER,
    AMAZON_HUB,
    AMAZON_HUB_CODE,
    AMAZON_ORDER,
    AMAZON_ORDER_TRACKING,
    AMAZON_OTP,
    AMAZON_OTP_CODE,
    AMAZON_OTP_DETAILS,
    ATTR_CODE,
    ATTR_GRID_IMAGE_NAME,
    ATTR_IMAGE,
    ATTR_IMAGE_NAME,
    ATTR_IMAGE_PATH,
    ATTR_ORDER,
    ATTR_TRACKING_NUM,
    ATTR_USPS_IMAGE,
    CONF_AMAZON_DOMAIN,
    CONF_AMAZON_ENABLED,
    CONF_DHL_BRIEF_ENABLED,
    CONF_PATH,
    DOMAIN,
    IMAGE_SENSORS,
    SENSOR_TYPES,
    VERSION,
)

_LOGGER = logging.getLogger(__name__)

DELIVERED_SUFFIXES = {"delivered"}

# Sensors enabled out-of-the-box; everything else starts disabled and can be
# switched on from the HA entity list without re-running the config wizard.
_DEFAULT_ENABLED: frozenset[str] = frozenset(
    {
        "mail_updated",
        "zpackages_transit",
        "zpackages_delivered",
        "universal_packages",
        # DHL Briefankündigung – enabled when the feature is on
        "dhl_brief_anzahl",
        # Data source for the custom card's history section (auto-discovery)
        "packages_history",
    }
)


async def async_setup_entry(
    hass,
    entry: MailAndPackagesConfigEntry,
    async_add_entities,
):
    """Set up the sensor entities."""
    coordinator = entry.runtime_data.coordinator

    amazon_enabled = entry.data.get(CONF_AMAZON_ENABLED, False)
    dhl_brief_enabled = entry.data.get(CONF_DHL_BRIEF_ENABLED, False)

    sensors = [
        PackagesSensor(entry, description, coordinator)
        for key, description in SENSOR_TYPES.items()
        if (amazon_enabled or not key.startswith("amazon_"))
        and (dhl_brief_enabled or not key.startswith("dhl_brief_"))
    ]

    sensors.extend(
        ImagePathSensors(hass, entry, value, coordinator)
        for value in IMAGE_SENSORS.values()
    )

    async_add_entities(sensors, False)


def _pickup_attributes(data: dict) -> dict:
    """Expose only explicit deadlines and calculate elapsed time in UTC."""
    result = {ATTR_TRACKING_NUM: data.get("inpost_pl_ready_tracking", [])}
    deadlines = data.get("inpost_pl_ready_deadlines", {})
    valid = {}
    for number, raw in deadlines.items():
        when = dt_util.parse_datetime(raw) if isinstance(raw, str) else None
        if when and when.tzinfo:
            valid[number] = when
    if valid:
        earliest = min(valid.values())
        result["pickup_deadlines"] = {n: t.isoformat() for n, t in valid.items()}
        result["next_pickup_deadline"] = earliest.isoformat()
        result["pickup_hours_remaining"] = max(
            0, round((earliest - dt_util.utcnow()).total_seconds() / 3600, 1)
        )
    return result


class PackagesSensor(CoordinatorEntity, SensorEntity):
    """Representation of a sensor."""

    def __init__(
        self,
        config: ConfigEntry,
        sensor_description: SensorEntityDescription,
        coordinator: Any,
    ):
        """Initialize the sensor."""
        super().__init__(coordinator)
        self.entity_description = sensor_description
        self.coordinator = coordinator
        self._config = config
        self._name = sensor_description.name
        self.type = sensor_description.key
        self._host = config.data[CONF_HOST]
        self._unique_id = self._config.entry_id
        self.data = self.coordinator.data
        parts = self.type.split("_")
        if len(parts) > 1:
            prefix = "_".join(parts[:-1])
            if parts[-1] in DELIVERED_SUFFIXES:
                self._tracking_key = f"{prefix}_delivered_tracking"
            else:
                self._tracking_key = f"{prefix}_tracking"
        else:
            self._tracking_key = f"{self.type}_tracking"

    @property
    def entity_registry_enabled_default(self) -> bool:
        """Enable only common summary sensors by default; others start disabled."""
        return self.type in _DEFAULT_ENABLED

    @property
    def device_info(self) -> dict:
        """Return device information about the mailbox."""
        return {
            "connections": {(DOMAIN, self._unique_id)},
            "name": self._host,
            "manufacturer": "IMAP E-Mail",
            "sw_version": VERSION,
        }

    @property
    def unique_id(self) -> str:
        """Return a unique, Home Assistant friendly identifier for this entity."""
        return f"sensor_{self._host}_{self.type}_{self._unique_id}"

    @property
    def name(self) -> str:
        """Return the name of the sensor."""
        return self._name

    @property
    def native_value(self) -> Any:
        """Return the state of the sensor."""
        if self.coordinator.data is None:
            return None
        value = self.coordinator.data.get(self.type)

        if self.type == "mail_updated":
            # Safely handle string vs datetime to prevent ValueError
            if isinstance(value, str):
                try:
                    value = datetime.datetime.fromisoformat(value)
                except ValueError:
                    value = datetime.datetime.now(datetime.UTC)
            elif value is None:
                value = datetime.datetime.now(datetime.UTC)
        return value

    @property
    def should_poll(self) -> bool:
        """No need to poll. Coordinator notifies entity of updates."""
        return False

    @property
    def available(self) -> bool:
        """Return if entity is available."""
        return (
            self.coordinator.last_update_success and self.coordinator.data is not None
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any]:  # noqa: C901
        """Return device specific state attributes."""
        attr = {}
        data = self.coordinator.data
        if data is None:
            return attr

        if any(
            sensor in self.type
            for sensor in ["_delivering", "_delivered", "_packages", "_exception"]
        ):
            if tracking := data.get(self._tracking_key):
                attr[ATTR_TRACKING_NUM] = tracking

        if self.type in {"inpost_pl_ready", "zpackages_ready"}:
            return _pickup_attributes(data)
        if "Amazon" in self._name:
            self._add_amazon_attributes(attr, data)
        elif self._name == "Mail USPS Mail":
            if image_name := data.get(ATTR_IMAGE_NAME):
                attr[ATTR_IMAGE] = image_name
        elif self.type == "universal_packages":
            attr["tracking_schema_version"] = 1
            attr["config_entry_id"] = self._unique_id
            if details := data.get("universal_tracking_details"):
                attr["tracking_details"] = details
        elif self.type == "dhl_brief_anzahl":
            self._add_dhl_brief_attributes(attr, data)
        elif self.type == "packages_history":
            attr["history"] = data.get("packages_history_details", [])

        return attr

    def _add_dhl_brief_attributes(self, attr: dict, data: dict) -> None:
        """Add DHL Briefankündigung letter list to attributes."""
        if letters := data.get("dhl_brief_letters"):
            letter_list = []
            for entry in letters:
                item = {"id": entry.get("id"), "date": str(entry.get("date", ""))}
                # Letter previews are saved under <config>/www/... which HA
                # serves at /local/... -- expose that URL for dashboard cards.
                if image_path := entry.get("image_path"):
                    normalized = str(image_path).replace("\\", "/")
                    if "/www/" in normalized:
                        item["image"] = "/local/" + normalized.split("/www/", 1)[1]
                letter_list.append(item)
            attr["letters"] = letter_list

    def _add_amazon_attributes(self, attr: dict, data: dict) -> None:  # noqa: C901
        """Add Amazon specific attributes to the sensor.

        Type-specific branches must come first: the generic AMAZON_ORDER
        fallback used to shadow the hub/OTP branches whenever any order
        data existed, so those sensors never exposed their codes.
        """
        # The configured marketplace domain lets dashboards build direct
        # order links (https://www.<domain>/gp/your-account/order-details).
        attr["domain"] = self._config.data.get(CONF_AMAZON_DOMAIN, "amazon.com")

        # order id -> TBA tracking number, when the mail contained one.
        if tracking_map := data.get(AMAZON_ORDER_TRACKING):
            attr["tracking"] = tracking_map

        if self.type == AMAZON_EXCEPTION:
            if order := data.get(AMAZON_EXCEPTION_ORDER, data.get(ATTR_ORDER)):
                attr[ATTR_ORDER] = order
        elif self.type == AMAZON_HUB:
            if code := data.get(AMAZON_HUB_CODE, data.get(ATTR_CODE)):
                attr[ATTR_CODE] = code
        elif self.type == AMAZON_OTP:
            if code := data.get(AMAZON_OTP_CODE, data.get(ATTR_CODE)):
                attr[ATTR_CODE] = code
            if details := data.get(AMAZON_OTP_DETAILS):
                attr["details"] = details
        elif self.type == AMAZON_DELIVERED:
            if orders := data.get(AMAZON_DELIVERED_ORDERS):
                attr[ATTR_ORDER] = orders
        elif order := data.get(AMAZON_ORDER):
            attr[ATTR_ORDER] = order


class ImagePathSensors(CoordinatorEntity, SensorEntity):
    """Representation of a sensor."""

    def __init__(
        self,
        hass: HomeAssistant,
        config: ConfigEntry,
        sensor_description: SensorEntityDescription,
        coordinator: Any,
    ):
        """Initialize the sensor."""
        super().__init__(coordinator)
        self.entity_description = sensor_description
        self.hass = hass
        self.coordinator = coordinator
        self._config = config
        self._name = sensor_description.name
        self.type = sensor_description.key
        self._host = config.data[CONF_HOST]
        self._unique_id = self._config.entry_id

    @property
    def device_info(self) -> dict:
        """Return device information about the mailbox."""
        return {
            "connections": {(DOMAIN, self._unique_id)},
            "name": self._host,
            "manufacturer": "IMAP E-Mail",
            "sw_version": VERSION,
        }

    @property
    def unique_id(self) -> str:
        """Return a unique, Home Assistant friendly identifier for this entity."""
        return f"sensor_{self._host}_{self.type}_{self._unique_id}"

    @property
    def name(self) -> str:
        """Return the name of the sensor."""
        return self._name

    @property
    def native_value(self) -> str | None:
        """Return the state of the sensor."""
        if self.coordinator.data is None:
            return None

        image = ""
        the_path = None

        image = self.coordinator.data.get(ATTR_USPS_IMAGE)

        grid_image = self.coordinator.data.get(ATTR_GRID_IMAGE_NAME)

        path = self.coordinator.data.get(
            ATTR_IMAGE_PATH,
            self._config.data.get(CONF_PATH),
        )

        if self.type == "usps_mail_image_system_path" and image:
            _LOGGER.debug("Updating system image path to: %s", path)
            the_path = f"{self.hass.config.path()}/{path}{image}"
        elif self.type == "usps_mail_grid_image_path" and grid_image:
            _LOGGER.debug("Updating grid image path to: %s", path)
            the_path = f"{self.hass.config.path()}/{path}{grid_image}"
        elif self.type == "usps_mail_image_url" and image:
            url = self._get_base_url()
            if url:
                the_path = f"{url.rstrip('/')}/local/mail_and_packages/{image}"
        return the_path

    def _get_base_url(self) -> str | None:
        """Return the best available base URL for building image links.

        Priority: explicit external URL → HA Cloud remote URL → internal URL.
        """
        if self.hass.config.external_url:
            return self.hass.config.external_url

        # Try Home Assistant Cloud (Nabu Casa) — its remote URL is not exposed via
        # hass.config.external_url when "Use Home Assistant Cloud" is selected.
        try:
            from homeassistant.components.cloud import (  # noqa: PLC0415
                CloudNotAvailable,
                async_remote_ui_url,
            )
        except ImportError:
            pass
        else:
            try:
                return async_remote_ui_url(self.hass)
            except (CloudNotAvailable, KeyError):
                _LOGGER.debug("HA Cloud remote URL not available.")

        if self.hass.config.internal_url:
            _LOGGER.debug("Falling back to internal URL for image link.")
            return self.hass.config.internal_url

        return None

    @property
    def should_poll(self) -> bool:
        """No need to poll. Coordinator notifies entity of updates."""
        return False

    @property
    def available(self) -> bool:
        """Return if entity is available."""
        return (
            self.coordinator.last_update_success and self.coordinator.data is not None
        )
