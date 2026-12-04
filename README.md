# ArcTune

Monitor Intel GPUs, adjust power and voltage, and compare energy use on Linux.

- Independent settings and verified voltage curves for each supported card
- Whole-millivolt adjustments, clock limits and named profiles
- Timed trials with automatic rollback
- Optional startup and wake restoration
- Temperature, power, fan and clock history with local session exports

## Installation

[Download the latest release](https://github.com/somemoretea/ArcTune/releases/latest) · [Verify the download](docs/releases.md#installation-and-recovery)

On Debian or Ubuntu, open the `.deb` with your software installer, then launch **ArcTune** from Applications. To build from source, run `./packaging/build-deb.sh`.

**Undervolting requires a patched Xe driver.** The included [kernel patch](kernel/xe-7.2.6.patch) targets Linux 7.2.6. Review [hardware integration](docs/development.md) before planning a driver build.

Monitoring uses available Linux sensors. Tuning additionally requires the matching Xe driver, an enrolled factory baseline and authorized access to the controller. The application package includes service definitions. Installing it alone does not replace a kernel driver or authorize users.

## Hardware support

Arc Pro B70 tuning has been exercised on two cards with Linux 7.2.6, including independent voltage changes, timed and manual rollback and deep sleep restoration. Other Intel devices can expose monitoring data. Compatibility varies by board, firmware and kernel.

Begin at factory settings. An accepted voltage curve can still be unstable during workloads. The advanced range is a software limit. Check your own hardware before enabling automatic restoration.

## Updates

Select **Updates** to check GitHub Releases, read changes and install a verified update. Daily notifications are optional. Profiles and startup settings stay in place. Driver changes are handled separately. See [release setup](docs/releases.md).

Profiles and sessions stay in the user's application data directory. The controller stores factory baselines and restoration settings separately under `/var/lib/arctune`.

[Contributing](CONTRIBUTING.md) · [Hardware integration](docs/development.md) · [Credits](NOTICE.md)
