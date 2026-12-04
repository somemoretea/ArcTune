<p align="center"><img src="assets/arctune.svg" width="82" alt=""></p>
<h1 align="center">ArcTune</h1>
<p align="center">Monitor power, tune voltage and compare Intel Arc GPUs on Linux.</p>
<p align="center">
<a href="https://github.com/somemoretea/ArcTune/releases/latest"><img alt="Stable release" src="https://img.shields.io/github/v/release/somemoretea/ArcTune?label=Download&color=19876e"></a>
<a href="https://github.com/somemoretea/ArcTune/actions/workflows/checks.yml"><img alt="Checks" src="https://github.com/somemoretea/ArcTune/actions/workflows/checks.yml/badge.svg"></a>
<a href="LICENSE"><img alt="GPL v2" src="https://img.shields.io/badge/license-GPL%20v2-blue"></a>
</p>

**[Download for Debian and Ubuntu](https://github.com/somemoretea/ArcTune/releases/latest)** · [Setup](docs/development.md) · [Benchmarks](docs/benchmarks.md) · [Recovery](docs/recovery.md)

![Two Arc Pro B70 cards with separate telemetry and verified settings](docs/images/overview.png)

## Get started

1. Download the `.deb` from the latest release, [verify it](docs/releases.md#installation-and-recovery) and open it with your software installer.
2. Launch **ArcTune → Hardware** to check available sensors and tuning support.
3. For undervolting, read [setup](docs/development.md) and [recovery](docs/recovery.md), then choose **Hardware → Enable tuning** on a supported system. ArcTune builds the driver and guides you through factory verification. You choose when to power off.

The screenshots and guided setup describe the 1.2 development build. The published 1.1.0 package lacks the setup helpers. To build this checkout, run `./packaging/build-deb.sh`.

## Compatibility

| Hardware | Monitoring | Voltage and power controls |
|---|---|---|
| Arc Pro B70 | Tested on two cards | Tested with patched Xe on Linux 7.2.6 |
| Other Intel GPUs | Depends on exposed sensors | Unsupported in the current controller |
| Multiple B70s | Combined power and individual readings | Independent per-card curves and limits |

The new setup helpers target Ubuntu x86-64 with kernel `7.2.6-070206-generic`. A clean module build passed. Full first-time deployment on another physical system still needs validation.

## Tune one card at a time

See applied and pending curves, adjust voltage in whole millivolts, set power and clock limits, and save named profiles. Try a timed change before keeping it. Startup and wake restoration are optional.

![Applied offset, power limit and factory voltage curve](docs/images/tuning.png)

The displayed values are examples from one card. An unstable offset can crash the system before a timed rollback. Start at factory settings.

## What did tuning save?

On one B70, a 230 W cap and −60 mV used **14.5% less board energy** than factory settings across three requests per setting. Completion took **2.2% longer**.

[![Energy per inference request](docs/images/energy.svg)](docs/benchmarks.md)

[Measurements, methodology and failed runs](docs/benchmarks.md) · [CSV](docs/benchmarks.csv)

## Common questions

**Can I monitor without a patched driver?** Yes, where Linux exposes readings. Unavailable sensors may show a dash.

**Will a kernel update keep tuning working?** Check Hardware after updating. A new kernel can require a matching Xe build.

**Does ArcTune upload my settings?** Profiles and recordings stay local. Optional daily release checks contact GitHub. Compatibility reports are exported locally for review.

**Can I undo changes?** Select **Factory settings → Apply** on each card. See [Recovery](docs/recovery.md) if the system cannot start normally.

## Community

[Report hardware](https://github.com/somemoretea/ArcTune/issues/new/choose) · [Contribute](CONTRIBUTING.md) · [Roadmap](docs/roadmap.md) · [Release process](docs/releases.md)

Independent community software. Thanks to [exzile](https://github.com/exzile/intel-arc-pro-fan-control) for the original Xe voltage-curve research. [Credits and licensing](NOTICE.md)
