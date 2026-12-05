<p align="center"><img src="assets/arctune.svg" width="82" alt=""></p>
<h1 align="center">ArcTune</h1>
<p align="center">Monitor your Intel Arc GPU on Linux. Lower the voltage on a supported Arc Pro B70 to get more performance at the same power limit.</p>
<p align="center">
<a href="https://github.com/somemoretea/ArcTune/releases/latest"><img alt="Stable release" src="https://img.shields.io/github/v/release/somemoretea/ArcTune?label=Download&color=19876e"></a>
<a href="https://github.com/somemoretea/ArcTune/actions/workflows/checks.yml"><img alt="Checks" src="https://github.com/somemoretea/ArcTune/actions/workflows/checks.yml/badge.svg"></a>
<a href="LICENSE"><img alt="GPL v2" src="https://img.shields.io/badge/license-GPL%20v2-blue"></a>
</p>

## Quick start

1. Download the file ending in `.deb` under **Assets** and open it in your software installer. The app package is for Debian and Ubuntu. [Download ArcTune](https://github.com/somemoretea/ArcTune/releases/latest) · [Verify the download](docs/releases.md#installation-and-recovery)
2. Open **ArcTune → Hardware** to see what your GPU supports. You can start monitoring as soon as Linux provides sensor readings.
3. To undervolt a supported B70, check the setup requirements, then choose **Enable tuning** in **Hardware**. ArcTune guides you through setting up the driver and checking each card's factory settings. Expect a few power cycles on the first setup. [B70 setup guide](docs/development.md)
4. In **Tuning**, try a small change with **Test 60 s**. Test your usual workload before turning on automatic restoration at startup or after sleep. [Recovery guide](docs/recovery.md)

[Help test a B65, B60 or B50](#help-test-arc-pro-b65-b60-and-b50) · [Benchmarks](#performance-on-our-arc-pro-b70) · [Technical details](#technical-details) · [What's new in 1.3](docs/notes/1.3.0.md)

<a name="why-undervolt"></a>

## Performance on our Arc Pro B70

**At the same 180 W cap, −30 mV raised the average prompt clock by 100 MHz and processed the prompt 4.3% faster.** Both settings averaged 180.4 W.

| Power limit at −30 mV | Prompt rate (gain over stock voltage) | First token | Decode rate | Total time | Board energy |
|---|---:|---:|---:|---:|---:|
| 275 W (factory limit) | 2,687 tok/s (+1.5%) | 11.81 s | 83.4 tok/s | 24.14 s | 1.84 Wh |
| 230 W | 2,518 tok/s (+2.4%) | 12.61 s | 86.4 tok/s | 24.45 s | 1.56 Wh |
| 180 W | 2,180 tok/s (+4.3%) | 14.56 s | 76.9 tok/s | 27.86 s | 1.40 Wh |

Measured on one of our two ASRock Arc Pro B70 32 GB cards with Qwen3.8-27B EXL3 4-bit, 31,744 input tokens and 1,024 output tokens. Each row averages two runs. Speculative token acceptance varied, which affects decode speed. [Stock-voltage comparisons and per-run data](docs/benchmarks.md#32k-fixed-power-comparison--gpu-2)

## What held up in daily use

- **−35 mV at 230 W** stayed stable on both of our B70s across models and coding workloads up to 256K context. Larger contexts remain untested.
- **−50 and −60 mV** were reliable for us only with smaller models at 32K context or less. Some longer benchmarks passed, but multi-day coding and testing sessions crashed.

Stability varies by card. Start at factory settings and test your own workload before enabling automatic restoration.

![ArcTune showing separate voltage curves and power controls](docs/images/tuning.png)

## Help test Arc Pro B65, B60 and B50

[Compatibility table and community reports](docs/compatibility.md)

ArcTune identifies these cards by model and reads the sensors Linux exposes. From 1.3.2, **Tuning** shows a power slider when the standard Xe driver exposes a writable board limit. Voltage and clock controls require a supported B70 setup. [Intel's Linux GPU support matrix](https://dgpu-docs.intel.com/overview/support-matrix/omix-support-matrix.html)

1. Install ArcTune 1.3.2 or later with your current Linux driver. [Latest release](https://github.com/somemoretea/ArcTune/releases/latest)
2. Open **Hardware** and **Overview**. Check whether the card appears and which readings work at idle and during a workload you already use.
3. If **Tuning** offers a power slider, try a small reduction. Record the original limit, the value you requested and what the driver applied. The new control was tested in simulation and we welcome physical results. [Board power guide](docs/board-power.md)
4. Tell us your card's brand and model, Linux version, and which readings work or are missing. Use **Hardware → Copy report**, even if no GPU appears. Reports of install errors or missing cards are welcome. [Submit a hardware report](https://github.com/somemoretea/ArcTune/issues/new?template=hardware.md)

## Technical details

- **Monitoring** depends on the sensors Linux exposes for each card.
- **B70 tuning** uses a patched Xe driver. Guided setup targets Ubuntu x86-64 with dracut and kernel `7.2.6-070206-generic`. The driver builds successfully. A fresh install through the full boot and recovery sequence still needs independent hardware testing. [Setup](docs/development.md) · [Recovery](docs/recovery.md)
- **ArcTune 1.3.2** adds recognized board names, live board limits and power-only sliders on supported Xe setups. [Release notes](https://github.com/somemoretea/ArcTune/releases/tag/v1.3.2)

![Two B70s with independent settings and combined power monitoring](docs/images/overview.png)

[Report hardware](https://github.com/somemoretea/ArcTune/issues/new/choose) · [Contribute](CONTRIBUTING.md) · [Roadmap](docs/roadmap.md)

Independent community project. Thanks to [exzile](https://github.com/exzile/intel-arc-pro-fan-control) for the Xe voltage-curve research. [Credits](NOTICE.md)
