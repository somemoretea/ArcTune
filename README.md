<p align="center"><img src="assets/arctune.svg" width="82" alt=""></p>
<h1 align="center">ArcTune</h1>
<p align="center">Undervolt Intel Arc GPUs on Linux for more performance at the same power limit.</p>
<p align="center">
<a href="https://github.com/somemoretea/ArcTune/releases/latest"><img alt="Stable release" src="https://img.shields.io/github/v/release/somemoretea/ArcTune?label=Download&color=19876e"></a>
<a href="https://github.com/somemoretea/ArcTune/actions/workflows/checks.yml"><img alt="Checks" src="https://github.com/somemoretea/ArcTune/actions/workflows/checks.yml/badge.svg"></a>
<a href="LICENSE"><img alt="GPL v2" src="https://img.shields.io/badge/license-GPL%20v2-blue"></a>
</p>

**[Download for Debian and Ubuntu](https://github.com/somemoretea/ArcTune/releases/latest)** · [Setup](docs/development.md) · [Benchmarks](docs/benchmarks.md) · [Recovery](docs/recovery.md)

## Why undervolt?

A power cap limits how many watts the GPU can draw. Lowering voltage can help it sustain higher clocks within that limit.

On an Arc Pro B70, **−50 mV delivered 9.5% more decode tokens per second at the same 275 W cap** in a paired 27B inference test.

| 275 W cap | Prompt clock | Decode | Total time | Board energy |
|---|---:|---:|---:|---:|
| Factory voltage | 2,573 MHz | 43.5 tok/s | 106.3 s | 8.11 Wh |
| −50 mV | 2,672 MHz | 47.6 tok/s | 102.5 s | 7.72 Wh |

One run per setting, with 126,000 input and 1,024 output tokens. [More power limits, repeated runs and failures](docs/benchmarks.md)

## What held up in daily use

- **−35 mV at 230 W** stayed stable on both of our B70s across models and coding workloads up to 256K context. Larger contexts remain untested.
- **−50 and −60 mV** were reliable for us only with smaller models at 32K context or less. Some longer benchmarks passed, but multi-day coding and testing sessions crashed.

Stability varies by card. Start at factory settings and test your own workload before enabling automatic restoration.

![ArcTune showing separate voltage curves and power controls](docs/images/tuning.png)

## Get started

1. [Verify the download](docs/releases.md#installation-and-recovery) and install the `.deb`.
2. Open **Hardware** to check support. Monitoring uses available Linux sensors.
3. For B70 undervolting, review [setup](docs/development.md) and [recovery](docs/recovery.md), then select **Enable tuning**.

Guided setup targets Ubuntu x86-64, dracut and kernel `7.2.6-070206-generic`. The driver builds successfully. A fresh installation through the entire boot and recovery sequence still needs independent hardware testing.

![Two B70s with independent settings and combined power monitoring](docs/images/overview.png)

[Report hardware](https://github.com/somemoretea/ArcTune/issues/new/choose) · [Contribute](CONTRIBUTING.md) · [Roadmap](docs/roadmap.md)

Independent community project. Thanks to [exzile](https://github.com/exzile/intel-arc-pro-fan-control) for the Xe voltage-curve research. [Credits](NOTICE.md)
