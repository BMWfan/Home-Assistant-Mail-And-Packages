"""Mail and Packages Integration."""

import functools
import logging

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_RESOURCES
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ConfigEntryAuthFailed, ServiceValidationError
from homeassistant.helpers import (
    config_validation as cv,
)
from homeassistant.helpers import (
    device_registry as dr,
)
from homeassistant.helpers import (
    issue_registry as ir,
)
from homeassistant.util import dt as dt_util

from . import const
from .const import (
    ATTR_IMAGE_NAME,
    ATTR_IMAGE_PATH,
    AUTH_TYPE_PASSWORD,
    CONF_17TRACK_API_KEY,
    CONF_AMAZON_CUSTOM_IMG,
    CONF_AMAZON_CUSTOM_IMG_FILE,
    CONF_AMAZON_DAYS,
    CONF_AMAZON_DOMAIN,
    CONF_AMAZON_FWDS,
    CONF_AUTH_TYPE,
    CONF_FEDEX_CUSTOM_IMG,
    CONF_FEDEX_CUSTOM_IMG_FILE,
    CONF_FOLDER,
    CONF_FORWARDED_EMAILS,
    CONF_GENERIC_CUSTOM_IMG,
    CONF_GENERIC_CUSTOM_IMG_FILE,
    CONF_IMAGE_SECURITY,
    CONF_IMAP_SECURITY,
    CONF_IMAP_TIMEOUT,
    CONF_PATH,
    CONF_SCAN_INTERVAL,
    CONF_STORAGE,
    CONF_UPS_CUSTOM_IMG,
    CONF_UPS_CUSTOM_IMG_FILE,
    CONF_VERIFY_SSL,
    CONF_WALMART_CUSTOM_IMG,
    CONF_WALMART_CUSTOM_IMG_FILE,
    CONFIG_VER,
    DEFAULT_AMAZON_CUSTOM_IMG_FILE,
    DEFAULT_AMAZON_DAYS,
    DEFAULT_FEDEX_CUSTOM_IMG_FILE,
    DEFAULT_GENERIC_CUSTOM_IMG_FILE,
    DEFAULT_UPS_CUSTOM_IMG_FILE,
    DEFAULT_WALMART_CUSTOM_IMG_FILE,
    DOMAIN,
    ISSUE_URL,
    PLATFORMS,
    VERSION,
)
from .coordinator import (
    MailAndPackagesConfigEntry,
    MailAndPackagesData,
    MailDataUpdateCoordinator,
)
from .search_rules import CONF_SEARCH_RULES
from .shippers.universal import guess_carrier
from .utils.image import default_image_path, hash_file

__all__ = [
    "ATTR_IMAGE_NAME",
    "ATTR_IMAGE_PATH",
    "AUTH_TYPE_PASSWORD",
    "CONFIG_VER",
    "CONF_AMAZON_CUSTOM_IMG",
    "CONF_AMAZON_CUSTOM_IMG_FILE",
    "CONF_AMAZON_DAYS",
    "CONF_AMAZON_DOMAIN",
    "CONF_AMAZON_FWDS",
    "CONF_AUTH_TYPE",
    "CONF_FEDEX_CUSTOM_IMG",
    "CONF_FEDEX_CUSTOM_IMG_FILE",
    "CONF_GENERIC_CUSTOM_IMG",
    "CONF_GENERIC_CUSTOM_IMG_FILE",
    "CONF_IMAGE_SECURITY",
    "CONF_IMAP_SECURITY",
    "CONF_IMAP_TIMEOUT",
    "CONF_PATH",
    "CONF_SCAN_INTERVAL",
    "CONF_STORAGE",
    "CONF_UPS_CUSTOM_IMG",
    "CONF_UPS_CUSTOM_IMG_FILE",
    "CONF_VERIFY_SSL",
    "CONF_WALMART_CUSTOM_IMG",
    "CONF_WALMART_CUSTOM_IMG_FILE",
    "DEFAULT_AMAZON_CUSTOM_IMG_FILE",
    "DEFAULT_AMAZON_DAYS",
    "DEFAULT_FEDEX_CUSTOM_IMG_FILE",
    "DEFAULT_GENERIC_CUSTOM_IMG_FILE",
    "DEFAULT_UPS_CUSTOM_IMG_FILE",
    "DEFAULT_WALMART_CUSTOM_IMG_FILE",
    "DOMAIN",
    "ISSUE_URL",
    "PLATFORMS",
    "VERSION",
    "MailAndPackagesConfigEntry",
    "MailAndPackagesData",
    "MailDataUpdateCoordinator",
    "const",
    "default_image_path",
    "hash_file",
]

_LOGGER = logging.getLogger(__name__)


CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config_entry: MailAndPackagesConfigEntry):  # pylint: disable=unused-argument
    """Disallow configuration via YAML."""
    return True


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: MailAndPackagesConfigEntry,
) -> bool:
    """Load the saved entities."""
    _LOGGER.info(
        "Version %s is starting, if you have any issues please report them here: %s",
        VERSION,
        ISSUE_URL,
    )
    hass.data.setdefault(DOMAIN, {})
    updated_config = config_entry.data.copy()

    # Sort the legacy `resources` list when present. It only exists on configs
    # migrated from before the fork replaced the resources-editing UI with the
    # per-carrier `*_enabled` flags -- fresh installs never get the key, and
    # accessing it unconditionally made every new config entry fail setup with
    # KeyError: 'resources'. The coordinator treats a missing key as "no
    # filter", so leaving it absent is the intended state, not an empty list.
    if CONF_RESOURCES in updated_config:
        updated_config[CONF_RESOURCES] = sorted(updated_config[CONF_RESOURCES])

    if updated_config != config_entry.data:
        hass.config_entries.async_update_entry(config_entry, data=updated_config)

    # Variables for data coordinator
    config = dict(config_entry.data)
    if CONF_SEARCH_RULES in config_entry.options:
        config[CONF_SEARCH_RULES] = config_entry.options[CONF_SEARCH_RULES]

    # Setup the data coordinator
    coordinator = MailDataUpdateCoordinator(hass, config, config_entry)

    try:
        await coordinator.async_config_entry_first_refresh()
    except ConfigEntryAuthFailed:
        ir.async_create_issue(
            hass,
            DOMAIN,
            f"auth_failed:{config_entry.entry_id}",
            is_fixable=True,
            severity=ir.IssueSeverity.ERROR,
            translation_key="auth_failed",
            data={"entry_id": config_entry.entry_id},
        )
        raise
    config_entry.runtime_data = MailAndPackagesData(coordinator=coordinator, cameras=[])
    await hass.config_entries.async_forward_entry_setups(config_entry, PLATFORMS)
    loaded = hass.data[DOMAIN].setdefault("loaded_entries", {})
    loaded[config_entry.entry_id] = config_entry
    if hass.services.has_service(DOMAIN, "add_tracking"):
        return True

    # Manual shipment add/remove -- gated behind a 17track API key, since
    # that's what gets a manually-added number its status/history at all
    # (no email ever mentions it, so the normal IMAP scan can't find it).
    hass.services.async_register(
        DOMAIN,
        "add_tracking",
        functools.partial(_handle_add_tracking, hass),
        schema=vol.Schema(
            {
                vol.Required("tracking_number"): cv.string,
                vol.Optional("config_entry_id"): cv.string,
                vol.Optional("retailer"): cv.string,
                vol.Optional("memo"): cv.string,
            }
        ),
    )

    hass.services.async_register(
        DOMAIN,
        "remove_tracking",
        functools.partial(_handle_remove_tracking, hass),
        schema=vol.Schema(
            {
                vol.Required("tracking_number"): cv.string,
                vol.Optional("config_entry_id"): cv.string,
            }
        ),
    )

    return True


def _target_entry(hass: HomeAssistant, call: ServiceCall) -> MailAndPackagesConfigEntry:
    """Never infer ownership from entry order or broadcast a private shipment."""
    loaded = hass.data[DOMAIN]["loaded_entries"]
    target = call.data.get("config_entry_id")
    if (
        target is None
        and len(loaded) == 1
        and len(hass.config_entries.async_entries(DOMAIN)) == 1
    ):
        return next(iter(loaded.values()))
    if target not in loaded:
        raise ServiceValidationError("Select one loaded mailbox with config_entry_id")
    return loaded[target]


async def _handle_add_tracking(hass: HomeAssistant, call: ServiceCall) -> None:
    """Enrich a manually-added tracking number via 17track right away."""
    number = call.data["tracking_number"].strip()
    if not number:
        return
    entry = _target_entry(hass, call)
    if not entry.data.get(CONF_17TRACK_API_KEY):
        _LOGGER.warning(
            "mail_and_packages.add_tracking: no 17track API key "
            "configured on entry %s, ignoring",
            entry.entry_id,
        )
        return
    c = entry.runtime_data.coordinator
    async with c.tracking_lock:
        if c.unloading or _target_entry(hass, call).runtime_data.coordinator is not c:
            raise ServiceValidationError("Mailbox is unloading")
        c._manual_tracking[number] = {  # noqa: SLF001
            "carrier": guess_carrier(number),
            "retailer": call.data.get("retailer") or None,
            "memo": call.data.get("memo") or None,
            "added": dt_util.now().date().isoformat(),
        }
        await c._async_save_tracking()  # noqa: SLF001

        # Enrich immediately via 17track instead of waiting for the next
        # scheduled scan -- this touches only 17track, not IMAP, so it's
        # cheap. Strip any stale manual entries first so repeat calls
        # (add another number before the next real scan) don't
        # duplicate previously-added ones.
        c.data["universal_tracking_details"] = [
            item
            for item in (c.data.get("universal_tracking_details") or [])
            if item.get("source") != "manual"
        ]
        c.data["universal_packages"] = len(c.data["universal_tracking_details"])
        today_iso = dt_util.now().date().isoformat()
        await c._process_manual_tracking(c.data, entry.data, today_iso)  # noqa: SLF001
        await c._async_save_tracking()  # noqa: SLF001
        c.data["packages_history"] = len(c._history)  # noqa: SLF001
        c.data["packages_history_details"] = list(c._history)  # noqa: SLF001
        c.update_tracking_repair()
        c.async_update_listeners()


async def _handle_remove_tracking(hass: HomeAssistant, call: ServiceCall) -> None:
    """Remove a manually-tracked shipment or history entry by number."""
    number = call.data["tracking_number"].strip()
    entry = _target_entry(hass, call)
    c = entry.runtime_data.coordinator
    async with c.tracking_lock:
        if c.unloading or _target_entry(hass, call).runtime_data.coordinator is not c:
            raise ServiceValidationError("Mailbox is unloading")
        had_manual = c._manual_tracking.pop(number, None) is not None  # noqa: SLF001
        before = len(c._history)  # noqa: SLF001
        # Amazon history records are keyed by "order", not "number" (see
        # _record_amazon_delivered_history) -- match either so an
        # Amazon archive entry can be removed the same way as a
        # tracking-number one.
        c._history = [  # noqa: SLF001
            record
            for record in c._history  # noqa: SLF001
            if record.get("number") != number and record.get("order") != number
        ]
        had_history = len(c._history) != before  # noqa: SLF001
        if not (had_manual or had_history):
            return

        await c._async_save_tracking()  # noqa: SLF001
        c.data["universal_tracking_details"] = [
            item
            for item in (c.data.get("universal_tracking_details") or [])
            if item.get("number") != number or item.get("source") != "manual"
        ]
        c.data["universal_packages"] = len(c.data["universal_tracking_details"])
        c.data["packages_history"] = len(c._history)  # noqa: SLF001
        c.data["packages_history_details"] = list(c._history)  # noqa: SLF001
        c.async_update_listeners()


async def async_remove_config_entry_device(  # pylint: disable-next=unused-argument
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    device_entry: dr.DeviceEntry,
) -> bool:
    """Remove config entry from a device if its no longer present."""
    return not any(
        identifier
        for identifier in device_entry.identifiers
        if identifier[0] == DOMAIN
        and config_entry.runtime_data.get_device(identifier[1])
    )


async def async_unload_entry(
    hass: HomeAssistant,
    config_entry: MailAndPackagesConfigEntry,
) -> bool:
    """Handle removal of an entry."""
    _LOGGER.debug("Attempting to unload sensors from the %s integration", DOMAIN)

    coordinator = config_entry.runtime_data.coordinator
    coordinator.unloading = True
    unload_ok = False
    try:
        # Drain pending writes before another coordinator can read this store.
        async with coordinator.tracking_lock:
            pass
        unload_ok = await hass.config_entries.async_unload_platforms(
            config_entry, PLATFORMS
        )
    finally:
        if not unload_ok:
            coordinator.unloading = False
    if unload_ok:
        loaded = hass.data[DOMAIN]["loaded_entries"]
        loaded.pop(config_entry.entry_id, None)
        if not loaded:
            for service in ("add_tracking", "remove_tracking", "update_image"):
                hass.services.async_remove(DOMAIN, service)
    return unload_ok


async def async_migrate_entry(hass, config_entry):
    """Migrate an old config entry."""
    version = config_entry.version
    new_version = CONFIG_VER

    _LOGGER.debug("Migrating from version %s", version)
    updated_config = {**config_entry.data}

    _migrate_legacy_versions(updated_config, version, config_entry)
    _apply_default_config(updated_config)

    if updated_config != config_entry.data:
        hass.config_entries.async_update_entry(
            config_entry,
            data=updated_config,
            version=new_version,
        )

    _LOGGER.debug("Migration complete to version %s", new_version)

    return True


def _migrate_legacy_versions(updated_config, version, config_entry):
    """Handle migration of legacy versions."""
    _migrate_versions_1_to_3(updated_config, version, config_entry)
    _migrate_versions_4_to_16(updated_config, version)
    _migrate_version_17(updated_config, version)
    _migrate_version_18(updated_config, version)


def _migrate_versions_1_to_3(updated_config, version, config_entry):
    """Handle migration for versions 1 to 3."""
    if version == 1:
        if CONF_AMAZON_FWDS in updated_config:
            if not isinstance(updated_config[CONF_AMAZON_FWDS], list):
                updated_config[CONF_AMAZON_FWDS] = [
                    x.strip() for x in updated_config[CONF_AMAZON_FWDS].split(",")
                ]
            else:
                updated_config[CONF_AMAZON_FWDS] = []
        else:
            _LOGGER.warning("Missing configuration data: %s", CONF_AMAZON_FWDS)

        # Force path change
        updated_config[CONF_PATH] = "custom_components/mail_and_packages/images/"

        # Always on image security
        if not config_entry.data.get(CONF_IMAGE_SECURITY, False):
            updated_config[CONF_IMAGE_SECURITY] = True

        # Add default Amazon Days configuration
        updated_config[CONF_AMAZON_DAYS] = DEFAULT_AMAZON_DAYS

    # 2 -> 4
    if version <= 2:
        # Force path change
        updated_config[CONF_PATH] = "custom_components/mail_and_packages/images/"

        # Always on image security
        if not config_entry.data.get(CONF_IMAGE_SECURITY, False):
            updated_config[CONF_IMAGE_SECURITY] = True

        # Add default Amazon Days configuration
        updated_config[CONF_AMAZON_DAYS] = DEFAULT_AMAZON_DAYS

    if version <= 3:
        # Add default Amazon Days configuration
        updated_config[CONF_AMAZON_DAYS] = DEFAULT_AMAZON_DAYS


def _migrate_versions_4_to_16(updated_config, version):
    """Handle migration for versions 4 to 16."""
    _migrate_versions_4_to_7(updated_config, version)
    _migrate_versions_15_to_16(updated_config, version)


def _migrate_versions_4_to_7(updated_config, version):
    """Handle migration for versions 4 to 7."""
    if version <= 4:
        if CONF_AMAZON_FWDS in updated_config and updated_config[CONF_AMAZON_FWDS] == [
            '""',
        ]:
            updated_config[CONF_AMAZON_FWDS] = []

    if version <= 5:
        if CONF_VERIFY_SSL not in updated_config:
            updated_config[CONF_VERIFY_SSL] = True

    if version <= 6:
        if CONF_IMAP_SECURITY not in updated_config:
            updated_config[CONF_IMAP_SECURITY] = "SSL"

    if version <= 7:
        if CONF_AMAZON_DOMAIN not in updated_config:
            updated_config[CONF_AMAZON_DOMAIN] = "amazon.com"


def _migrate_versions_15_to_16(updated_config, version):
    """Handle migration for versions 15 to 16."""
    if version <= 15:
        if updated_config.get(CONF_IMAP_SECURITY) == "startTLS":
            updated_config[CONF_IMAP_SECURITY] = "SSL"
        if CONF_AUTH_TYPE not in updated_config:
            updated_config[CONF_AUTH_TYPE] = AUTH_TYPE_PASSWORD

    if version <= 16:
        if "auth" in updated_config:
            auth_data = updated_config.pop("auth")
            updated_config.update(auth_data)


def _migrate_version_17(updated_config, version):
    """Handle migration for version 17."""
    if version <= 17:
        fwds = updated_config.get(CONF_FORWARDED_EMAILS)
        if isinstance(fwds, str):
            if fwds and fwds != "(none)":
                updated_config[CONF_FORWARDED_EMAILS] = [
                    e.strip() for e in fwds.split(",") if e.strip()
                ]
            else:
                updated_config.pop(CONF_FORWARDED_EMAILS, None)


def _migrate_version_18(updated_config, version):
    """Handle migration for version 18."""
    if version <= 18:
        if CONF_FOLDER in updated_config:
            folder = updated_config[CONF_FOLDER]
            if isinstance(folder, str):
                updated_config[CONF_FOLDER] = folder.strip('"')
            elif isinstance(folder, (list, tuple, set)):
                updated_config[CONF_FOLDER] = [
                    f.strip('"') for f in folder if isinstance(f, str)
                ]


def _apply_default_config(updated_config):
    """Ensure default configurations are present."""
    # Require configs on all migration paths
    if CONF_PATH not in updated_config:
        updated_config[CONF_PATH] = "custom_components/mail_and_packages/images/"

    if CONF_RESOURCES not in updated_config:
        updated_config[CONF_RESOURCES] = []

    # Add default for image storage config
    if CONF_STORAGE not in updated_config:
        updated_config[CONF_STORAGE] = "custom_components/mail_and_packages/images/"

    _apply_courier_image_defaults(updated_config)
    _apply_walmart_generic_fedex_defaults(updated_config)


def _apply_courier_image_defaults(updated_config):
    """Apply default Amazon and UPS custom image configurations."""
    if CONF_AMAZON_CUSTOM_IMG not in updated_config:
        updated_config[CONF_AMAZON_CUSTOM_IMG] = False
    if CONF_AMAZON_CUSTOM_IMG_FILE not in updated_config:
        updated_config[CONF_AMAZON_CUSTOM_IMG_FILE] = DEFAULT_AMAZON_CUSTOM_IMG_FILE
    if CONF_UPS_CUSTOM_IMG not in updated_config:
        updated_config[CONF_UPS_CUSTOM_IMG] = False
    if CONF_UPS_CUSTOM_IMG_FILE not in updated_config:
        updated_config[CONF_UPS_CUSTOM_IMG_FILE] = DEFAULT_UPS_CUSTOM_IMG_FILE


def _apply_walmart_generic_fedex_defaults(updated_config):
    """Apply default Walmart, Generic and FedEx custom image configurations."""
    if CONF_WALMART_CUSTOM_IMG not in updated_config:
        updated_config[CONF_WALMART_CUSTOM_IMG] = False
    if CONF_WALMART_CUSTOM_IMG_FILE not in updated_config:
        updated_config[CONF_WALMART_CUSTOM_IMG_FILE] = DEFAULT_WALMART_CUSTOM_IMG_FILE
    if CONF_GENERIC_CUSTOM_IMG not in updated_config:
        updated_config[CONF_GENERIC_CUSTOM_IMG] = False
    if CONF_GENERIC_CUSTOM_IMG_FILE not in updated_config:
        updated_config[CONF_GENERIC_CUSTOM_IMG_FILE] = DEFAULT_GENERIC_CUSTOM_IMG_FILE

    if CONF_FEDEX_CUSTOM_IMG not in updated_config:
        updated_config[CONF_FEDEX_CUSTOM_IMG] = False
    if CONF_FEDEX_CUSTOM_IMG_FILE not in updated_config:
        updated_config[CONF_FEDEX_CUSTOM_IMG_FILE] = DEFAULT_FEDEX_CUSTOM_IMG_FILE
