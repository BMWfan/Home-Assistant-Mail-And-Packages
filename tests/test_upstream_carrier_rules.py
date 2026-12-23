"""Regression coverage for ported upstream notification rules."""

import pytest

from custom_components.mail_and_packages.const import SENSOR_DATA


@pytest.mark.parametrize(
    ("sensor", "field", "value"),
    [
        ("usps_delivering", "subject", "Expected Delivery by"),
        ("ups_delivered", "subject", "UPS Zustellbenachrichtigung"),
        ("ups_delivered", "subject", "Uw UPS pakket is bezorgd"),
        ("ups_delivered", "subject", "UPS Update: Package Delivered"),
        ("ups_delivered", "subject", "Actualización de UPS: Paquete entregado"),
        ("ups_delivering", "subject", "UPS Pre-Arrival: Your Driver is Arriving Soon!"),
        ("ups_delivering", "subject", "Ihr Paket kommt heute an"),
        (
            "ups_delivering",
            "subject",
            "UPS Update: Paket ist morgen für die Zustellung terminiert",
        ),
        (
            "ups_delivering",
            "subject",
            "UPS-update: pakket is gepland voor bezorging vandaag",
        ),
        ("ups_exception", "email", "pkginfo@ups.com"),
        ("ups_exception", "subject", "UPS Benachrichtigung bei Ausnahme"),
        ("fedex_delivered", "email", "trackingmail@fedex.com"),
        ("fedex_delivering", "email", "trackingmail@fedex.com"),
        ("fedex_delivering", "subject", "Your shipment is out for delivery"),
        ("fedex_exception", "email", "trackingmail@fedex.com"),
        ("dhl_delivered", "email", "paketankuendigung@dhl.de"),
        ("dhl_delivered", "email", "zustellung@dhl.de"),
        ("dhl_delivered", "subject", "Sendung liegt im Briefkasten"),
        ("dhl_delivering", "email", "paketankuendigung@dhl.de"),
        ("dhl_delivering", "email", "zustellung@dhl.de"),
        ("auspost_delivered", "subject", "Your parcel has been delivered"),
    ],
)
def test_upstream_notification_rules(sensor, field, value):
    """Preserve notification rules introduced upstream."""
    assert value in SENSOR_DATA[sensor][field]


def test_existing_fork_rules_are_preserved():
    """The port must not replace the fork's existing carrier rules."""
    assert "noreply@dpd.fr" in SENSOR_DATA["dpd_fr_delivered"]["email"]
    assert "noreply@gls-france.fr" in SENSOR_DATA["gls_delivered"]["email"]
    assert "ist unterwegs" in SENSOR_DATA["dhl_delivering"]["subject"]
