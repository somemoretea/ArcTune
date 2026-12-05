# Arc Pro compatibility reports

ArcTune tests below record a specific card, driver and operation. Community reports show what other users observed in Linux. A reported power limit is an observed setting. Tuning support can vary with board firmware and kernel.

## Tested with ArcTune

| Board | GPU / subsystem ID | Linux / ArcTune | Monitoring and power | Voltage |
|---|---|---|---|---|
| Two ASRock Arc Pro B70 Creator 32GB cards | `8086:e223` / `1849:6025` | Ubuntu, Xe 7.2.6 with ArcTune patch / 1.3.2 | Both cards detected. Factory ceiling 275 W. Both accepted a 230 → 229 W burst-limit trial and reverted to 230 W. | Both read back −35 mV after the test. [B70 test history](benchmarks.md) |

A later read of the same two cards returned different GSC MEI version records. GPU 1 reported `0:203.0.0.1589`. GPU 2 reported `0:203.0.0.1519` and `0:203.0.0.1582`. Both read 230 W in Xe. These are the raw records Linux exposes through MEI.

## Community observations

| GPU or board | GPU / subsystem ID | Linux or firmware context | What the report establishes |
|---|---|---|---|
| ASRock B70 Creator 32GB | `8086:e223` / `1849:6025` | Xe | Board exposed a 275 W burst limit. [B70 launcher hardware report](https://github.com/SergiioB/b70-launcher/issues/8) |
| Intel reference B70 | `8086:e223` / `8086:1701` | Xe, GSC `BMG__31.1058` in the upstream test | The tested firmware rejected voltage-curve access. Record as a limitation for that board and firmware. [Upstream investigation](https://github.com/exzile/intel-arc-pro-fan-control/blob/master/docs/B70-G31-MULTI-GPU.md) |
| ASRock B65 32GB | `8086:e222` / `1849:6027` | Debian 13, Xe on 6.17.13-21-pve, GuC 70.72.1 | Physical device detected and used for compute. Limit controls remain unverified for this report. [Intel Community report](https://community.intel.com/t/arc-pro-b65-onemkl-2026-2-2-fp16-gemm-incorrect-finite-results-with-beta-0/145354) |
| B65, board variant unspecified | `8086:e222` / unreported | Arch-based Linux, Xe on 7.2.5-3-omarchy | Board energy counter used for inference measurements. Reported cap 200 W. [B65 benchmark](https://github.com/snowopsdev/b65-benchmarks/blob/main/findings/phase0.md) |
| Sparkle B60 24GB Blower | `8086:e211` / `172f:0300` | Proxmox 6.17.2-2-pve | Identifies the board variant. No power write was documented. [Intel Community hardware report](https://community.intel.com/t/sparkle-intel-arc-pro-b60-24gb-blower-missing-sr-iov-capability/136092/6) |
| B60, board variant unspecified | `8086:e211` / unreported | Xe | 200 W burst limit, 400 W critical threshold, and no sustained-limit file. These fields describe different limits. [Linux sensor report](https://github.com/Syllo/nvtop/issues/493) |
| ASRock B60 Creator | `8086:e211` / unreported | Kernel 6.14.0-1011-intel, GSC `BMG__21.1177`, reported firmware data `0x5` | Firmware and PCI family identified through Intel's tool. [Intel XPU Manager hardware report](https://github.com/intel/xpumanager/issues/126) |
| Intel Arc Pro B50 in an SR-IOV guest | `8086:e212` / `8086:1114` | Xe guest, Proxmox 7.0.14 host, host GuC 70.72.1 | Guest recognized the virtual GPU. Physical-board power control remains unverified. [Intel Compute Runtime report](https://github.com/intel/compute-runtime/issues/1064) |

## Send a report

Open **Hardware → Copy report**. Tell us which physical card you tested and whether it ran on the host or in a guest. For a power test, mention the original limit, the requested value, the readback and whether you reverted it. The report includes the latest attempt per limit during the current ArcTune app session.

Firmware fields appear when available. ArcTune reads numeric GSC MEI version records exposed by Linux. If Intel's `xpu-smi` is already available to the current user, ArcTune also looks for GSC, OEM data and option ROM versions for the selected card. Firmware labels vary across tools. The report includes version fields only from this query. [Intel XPU-SMI discovery documentation](https://github.com/intel/xpumanager/blob/master/doc/smi_user_guide.md#discover-the-devices-in-this-machine)

[Submit a hardware report](https://github.com/somemoretea/ArcTune/issues/new?template=hardware.md)
