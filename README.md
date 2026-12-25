![GitHub License](https://img.shields.io/github/license/BMWfan/Home-Assistant-Mail-And-Packages)
[![hacs_badge](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://github.com/hacs/integration)
![GitHub release (latest by date)](https://img.shields.io/github/v/release/BMWfan/Home-Assistant-Mail-And-Packages)

![GitHub contributors](https://img.shields.io/github/contributors/BMWfan/Home-Assistant-Mail-And-Packages)
![GitHub commit activity](https://img.shields.io/github/commit-activity/y/BMWfan/Home-Assistant-Mail-And-Packages)
![GitHub last commit](https://img.shields.io/github/last-commit/BMWfan/Home-Assistant-Mail-And-Packages/test%2Fall-features)

## About Mail and Packages

The [Mail and Packages integration](https://github.com/BMWfan/Home-Assistant-Mail-And-Packages) connects to your email account and creates sensors tracking mail and packages scheduled for delivery **today**. It counts in-transit and delivered packages per shipper, generates a rotating GIF of USPS Informed Delivery mail images. Optional carrier lookups use external services.

## Credits

Huge contributions from [@firstof9](https://github.com/firstof9) moving the project forward and keeping it active!

<a href="https://www.buymeacoffee.com/Moralmunky" target="_blank"><img src="/docs/coffee.png" alt="Buy Us A Coffee" height="51px" width="217px" /></a>

## Features

- Per-shipper sensors for packages in transit, delivered, and exceptions
  - DPD UK delivery time slots from `yourorder@dpd.co.uk` and `yourdelivery@dpd.co.uk` count only on the day of the notice. Other DPD UK tracking messages retain the configured lookback window.
- USPS Informed Delivery — mail piece count and rotating GIF of today's mail images
- Camera entities per shipper with delivery images pulled directly from emails
  - Walmart accepts PNG and JPEG delivery photos. The configured filename stays the same for both formats.
- OAuth2 authentication support for Microsoft (Outlook/Exchange) and Google (Gmail)
- Email forwarding service support — match carrier emails via a forwarding header (e.g. SimpleLogin) or a per-carrier address list
- LLM vision grid image generation for use with AI-based automations
- All processing done locally on your Home Assistant instance — no data leaves your network

## How it works

From your Home Assistant instance, the integration connects via IMAP to the email account where your shipment notifications are sent. It checks the subject lines of today's emails from [supported shippers](https://github.com/moralmunky/Home-Assistant-Mail-And-Packages/wiki/Supported-Shipper-Requirements) against known delivery status language and counts matches. For USPS Informed Delivery emails it also downloads the mail piece images and combines them into a rotating GIF.

See the [wiki](https://github.com/moralmunky/Home-Assistant-Mail-And-Packages/wiki) for full details.

> **Note:** Emails cannot be deleted until the next day, but you can filter them into a dedicated folder and point the integration at that folder. Delivery images revert to the no-mail placeholder after the first scan past midnight, local time.

> **Privacy / Security:** Mail parsing runs locally. IMAP, remote images, configured carrier accounts and optional 17TRACK lookups contact external services. Tracking numbers are sent to 17TRACK when enabled. Files stored in the `www` folder are [publicly accessible](https://www.home-assistant.io/integrations/http/#hosting-files) by default — image filenames are randomised to reduce exposure. Two sensors are available for use in notifications:
> - `sensor.mail_image_system_path`
> - `sensor.mail_image_url` *(requires `External_URL` or `Internal_URL` to be set in HA general settings)*

### InPost Poland pickup

**Mail InPost.pl Ready** and **Mail Packages Ready** distinguish a parcel waiting in a locker from a completed pickup. Enable the entities in Home Assistant if needed. A locker placement message now counts as ready. An actual collection confirmation takes priority over an older ready notice. The summary currently covers InPost Poland. 17TRACK remains authoritative when configured.

For tracked parcels, the ready sensors expose `tracking_#`, plus `pickup_deadlines`, `next_pickup_deadline` and `pickup_hours_remaining` when a Polish notification supplies an explicit date and time for a single waybill. Dates use Home Assistant's local time zone. Remaining hours refresh during scans and stop at zero. A deadline alone never implies collection. Untracked notices can only contribute during the mail search window.

Ready records use the mailbox's existing private tracking store, with the same 14-day stale-record policy. Older stores load without conversion. For rollback, back up Home Assistant before upgrading. An older version ignores the optional pickup records and may drop them on the next save. Restore the backup to recover the prior tracking snapshot.

## Installation

### HACS (recommended)

Add `https://github.com/BMWfan/Home-Assistant-Mail-And-Packages` as a custom
integration repository in HACS. Select a reviewed tag with the
`mail_and_packages.zip` asset, restart Home Assistant and add Mail and Packages
under Devices & services. The upstream integration shares this domain. Install
only one copy. Back up before switching versions. See the [upgrade and rollback
guide](docs/mailbox-quality.md) for the test branch.

### Manual

Copy the `custom_components/mail_and_packages` folder into your Home Assistant `custom_components` directory and restart.

## Support & Documentation

| Resource | Link |
|---|---|
| Configuration & email settings | [Wiki](https://github.com/moralmunky/Home-Assistant-Mail-And-Packages/wiki/Configuration-and-Email-Settings) |
| Supported shippers & requirements | [Wiki](https://github.com/moralmunky/Home-Assistant-Mail-And-Packages/wiki/Supported-Shipper-Requirements) |
| Troubleshooting | [Wiki](https://github.com/moralmunky/Home-Assistant-Mail-And-Packages/wiki/Troubleshooting) |
| USPS Informed Delivery image | [Wiki](https://github.com/moralmunky/Home-Assistant-Mail-And-Packages/wiki/USPS-Informed-Delivery-Image) |
| Text summary templates | [Wiki](https://github.com/moralmunky/Home-Assistant-Mail-And-Packages/wiki/Mail-Summary-Message) |
| Notification examples | [Wiki](https://github.com/moralmunky/Home-Assistant-Mail-And-Packages/wiki/Notifications) |

## Contributing

Contributions are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines and [DEVCONTAINER.md](DEVCONTAINER.md) for setting up a local development environment. All PRs and releases are based on the `dev` branch.

### Custom search rules

Open **Settings → Devices & services → Mail and Packages → Configure** for the mailbox you want to edit. Select a generic carrier sensor. Add sender addresses and subject phrases to extend the built-in alternatives. For example, add a localized delivery subject under UPS Delivering. A new sender is trusted for all matching subjects on that sensor.

Body phrases are literal alternatives to any built-in body patterns. For a sensor without a body check, adding phrases enables a required filter. Each message counts once even when several phrases match. Subject additions are verified locally, including non-ASCII text. Use up to ten entries per field, each up to 160 printable characters without double quotes or backslashes. Clear all three fields to restore that sensor's defaults. Saving reloads only this mailbox.

Rules apply when the sensor uses email matching. They do not enable disabled searches, override 17TRACK status or modify specialized Amazon and mail parsers. Rules live in entry options, so account settings and historical tracking require no migration. Remove the rules before downgrading if you want to discard them.
