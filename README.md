<p align="center"><img src="assets/arctune.svg" width="82" alt=""></p>
<h1 align="center">ArcTune</h1>
<p align="center">Monitor and limit power on supported Intel Arc GPUs on Linux. Undervolt a supported Arc Pro B70 to get more performance at the same power limit.</p>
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

### Power capping at factory voltage · 16K

**The 230 W cap used 17.4% less GPU energy per request than factory settings.** The 180 W cap drew about 50 W less than 230 W, but the longer request used slightly more energy.

| Power limit | Mean GPU draw | Prompt tok/s | Observed decode tok/s | Total time | GPU energy |
|---|---:|---:|---:|---:|---:|
| 275 W (factory) | 274.5 W | 2,937 | 81.59 | 17.84 s | 1.360 Wh |
| 230 W | 230.3 W | 2,733 | 85.72 | 17.57 s | 1.124 Wh |
| 180 W | 180.5 W | 2,317 | 62.45 | 23.02 s | 1.154 Wh |

The 275 W and 230 W runs traded places in generation speed between repeats. At 275 W the GPU processed the prompt faster. At 230 W vLLM accepted more draft tokens on average, which can raise decode throughput.

### What −35 mV adds at the same cap · 16K

**Prompt throughput rose 2.7% at 230 W and 4.9% at 180 W.** Observed generation speed changed by about 1% or less, within the variation between runs.

| Power limit | Prompt tok/s | Observed decode tok/s | Total time | GPU energy |
|---|---:|---:|---:|---:|
| 275 W | 2,989 (+1.7%) | 80.93 | 17.79 s | 1.359 Wh |
| 230 W | 2,807 (+2.7%) | 86.46 | 17.31 s | 1.108 Wh |
| 180 W | 2,430 (+4.9%) | 63.13 | 22.54 s | 1.130 Wh |

Measured on one ASRock Arc Pro B70 32 GB using Qwen3.8-27B Uncensored EXL3 4-bit, with 15,360 input and 1,024 output tokens. Each setting averages two runs, with three at 275 W / 0 mV. [16K method and per-run data](docs/benchmarks.md#16k-power-and-voltage-sweep--gpu-2) · [Earlier 32K comparison](docs/benchmarks.md#32k-fixed-power-comparison--gpu-2)

### 230 W and −50 mV versus factory settings at 126K

In a separate series with 126,000 input tokens and 1,024 output tokens, **230 W and −50 mV used 13.9% less GPU energy and took 2.9% longer to finish**. Each row averages three completed runs on one ASRock B70. Both the power limit and the voltage changed in this test. [126K method and results](docs/benchmarks.md#one-card-at-a-time)

| Setting | Mean GPU draw | Decode tok/s | Total time | GPU energy |
|---|---:|---:|---:|---:|
| 275 W / 0 mV (factory) | 274.9 W | 45.0 | 106.82 s | 8.158 Wh |
| 230 W / −50 mV | 230.0 W | 44.4 | 109.91 s | 7.023 Wh |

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
