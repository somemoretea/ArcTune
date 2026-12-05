# Board detection and power limits

ArcTune recognizes Arc Pro GPU families from the PCI device ID. The PCI subsystem ID can identify the board maker and, for verified pairs, the exact board. Unmapped board IDs remain visible in Hardware reports.

| B70 board | Vendor-published board power | Source |
|---|---:|---|
| Intel reference | 230 W | [Intel specifications](https://www.intel.com/content/www/us/en/products/sku/245797/intel-arc-pro-b70-graphics/specifications.html) |
| ASRock Creator 32GB | 275 W in ASRock's workload test | [ASRock Creator test](https://asrock.com/blog/blog-details.asp?id=15&title=asrock-intel-arc-pro-b70-creator-32gb---premium-choice-of-edge-ai-computing) |
| ASRock Passive 32GB | See the card's reported settings | [ASRock Passive specifications](https://www.asrock.com/Graphics-Card/Intel/Intel%20Arc%20Pro%20B70%20Passive%2032GB/) |
| Sparkle Passive 32GB | 275 W | [Sparkle Passive specifications](https://sparklecomputer.com/wp-content/uploads/2026/06/B70-Passive-SBP70B-32G-pdf.pdf) |
| Sparkle Blower 32GB | 330 W | [Sparkle Blower specifications](https://www.sparkle.com.tw/en/products/view/23a450ddb59E) |
| Gunnir TF 32G | See the card's reported settings | [Gunnir TF product page](https://www.gunnir.com/home/product?id=80d82271-0381-41de-97e1-9e57ab659d57&modelid=d5512409-d36e-475e-8343-37a5301eb47f) |
| MAXSUN Fanless 32G | See the card's reported settings | [MAXSUN Fanless product page](https://www.maxsun.com.cn/2026/0326/6791.html) |

The tested ASRock Creator boards report PCI IDs `8086:e223` and `1849:6025`. The Intel reference pairing is `8086:e223` and `8086:1701`. Retail ratings in the table are reference information. ArcTune reads each runtime limit from the driver.

## Which number is which?

- **Board power** measures what the card actually draws.
- **Sustained limit (PL1)** uses Xe's `power1_max`.
- **Burst limit (PL2)** uses Xe's `power1_cap`. Some boards expose this control alone.
- **Rated** means the driver's published default rating, where the driver supplies one. It can differ from an active limit.

[Linux Xe hwmon ABI](https://kernel.googlesource.com/pub/scm/linux/kernel/git/torvalds/linux/+/5e0c67998152bdb91b056160449ee542b86271a5/Documentation/ABI/testing/sysfs-driver-intel-xe-hwmon)

On supported Xe setups with a writable board limit, Tuning shows a watt slider and a numeric field. The standalone control lowers the current limit for the running driver. It rechecks the limit with administrator approval and displays the driver’s readback. For an enrolled B70, the existing Tuning control retains the board's factory ceiling and its normal save and restore behavior.

GSC firmware, OEM board configuration and option ROM are separate components. A GPU or subsystem ID alone cannot identify their versions. Intel's IGSC tool can query those versions on a compatible MEI device. ArcTune uses the PCI identity and runtime readings for its controls. Include firmware versions in your report if you already know them. [Intel IGSC documentation](https://github.com/intel/igsc/blob/master/doc/introduction.rst)

ASRock Creator and Intel reference cards have been observed with different OEM configuration images despite sharing the same GPU device ID. Firmware versions can also vary across cards with the same subsystem ID. [Reference and ASRock B70 observations](https://github.com/exzile/intel-arc-pro-fan-control/blob/master/docs/B70-G31-MULTI-GPU.md)
