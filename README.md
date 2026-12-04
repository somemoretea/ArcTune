<p align="center"><img src="assets/arctune.svg" width="82" alt=""></p>
<h1 align="center">ArcTune</h1>
<p align="center">Undervolt Intel Arc GPUs on Linux for more performance at the same power limit.</p>
<p align="center">
<a href="https://github.com/somemoretea/ArcTune/releases/latest"><img alt="Stable release" src="https://img.shields.io/github/v/release/somemoretea/ArcTune?label=Download&color=19876e"></a>
<a href="https://github.com/somemoretea/ArcTune/actions/workflows/checks.yml"><img alt="Checks" src="https://github.com/somemoretea/ArcTune/actions/workflows/checks.yml/badge.svg"></a>
<a href="LICENSE"><img alt="GPL v2" src="https://img.shields.io/badge/license-GPL%20v2-blue"></a>
</p>

**[Download for Debian and Ubuntu](https://github.com/somemoretea/ArcTune/releases/latest)** · [Setup](docs/development.md) · [Benchmarks](docs/benchmarks.md) · [Recovery](docs/recovery.md)

The 1.3 source on main adds local profile controls, saved-session comparisons and per-GPU or combined energy tracking. [1.3 changes](docs/notes/1.3.0.md)

<a name="why-undervolt"></a>

## Performance on our Arc Pro B70

**At the same 180 W cap, −30 mV raised the average prompt clock by 100 MHz and processed the prompt 4.3% faster.** Both settings averaged 180.4 W.

| Power limit at −30 mV | Prompt rate (gain over stock voltage) | First token | Decode rate | Total time | Board energy |
|---|---:|---:|---:|---:|---:|
| 275 W (factory limit) | 2,687 tok/s (+1.5%) | 11.81 s | 83.4 tok/s | 24.14 s | 1.84 Wh |
| 230 W | 2,518 tok/s (+2.4%) | 12.61 s | 86.4 tok/s | 24.45 s | 1.56 Wh |
| 180 W | 2,180 tok/s (+4.3%) | 14.56 s | 76.9 tok/s | 27.86 s | 1.40 Wh |

Measured on GPU 2 with Qwen3.8-27B EXL3 4-bit, 31,744 input tokens and 1,024 output tokens. Each row averages two runs. Speculative token acceptance varied, which affects decode speed. [Stock-voltage comparisons and per-run data](docs/benchmarks.md#32k-fixed-power-comparison--gpu-2)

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
