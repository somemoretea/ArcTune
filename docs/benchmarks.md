# Arc Pro B70 inference benchmarks

Test hardware consisted of two ASRock Intel Arc Pro B70 32 GB cards. Cards A and B are separate physical boards.

## 16K power and voltage sweep · GPU 2

One ASRock Arc Pro B70 32 GB ran the B70 Launcher preset for Qwen3.8-27B Uncensored, EXL3 4-bit, on Linux 7.2.6. The launcher exposed GPU 2 only and capped context at 16,384 tokens. The request used 15,360 input and 1,024 output tokens with FP8 KV cache and three-token MTP speculation. Every setting had two measured runs, with an extra factory-voltage 275 W run.

| Limit | Offset | Runs | Prompt tok/s | Decode tok/s | Draft acceptance | First token | Total time | Mean W | Wh/request | Decode MHz | Peak GPU °C |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 275 W | 0 mV | 3 | 2,937 | 81.59 | 75.1% | 5.23 s | 17.84 s | 274.5 | 1.360 | 2,640 | 65.3 |
| 275 W | −35 mV | 2 | 2,989 | 80.93 | 72.8% | 5.14 s | 17.79 s | 275.1 | 1.359 | 2,743 | 66.5 |
| 230 W | 0 mV | 2 | 2,733 | 85.72 | 86.5% | 5.62 s | 17.57 s | 230.3 | 1.124 | 2,436 | 63.5 |
| 230 W | −35 mV | 2 | 2,807 | 86.46 | 85.8% | 5.47 s | 17.31 s | 230.3 | 1.108 | 2,493 | 64.0 |
| 180 W | 0 mV | 2 | 2,317 | 62.45 | 66.7% | 6.63 s | 23.02 s | 180.5 | 1.154 | 2,034 | 60.0 |
| 180 W | −35 mV | 2 | 2,430 | 63.13 | 65.0% | 6.32 s | 22.54 s | 180.4 | 1.130 | 2,110 | 61.5 |

[Download all 13 measured runs](benchmarks-16k.csv), including clocks, peak VRAM temperature, speculative token counts and output hashes.

### The third 275 W run

At factory voltage, the 275 W runs measured **73.36, 88.28 and 83.13 decode tok/s**, accepting **64.7%, 83.8% and 76.8%** of draft tokens. The first run started at 50 °C, the second at 59 °C and the third at 57 °C. The confirmation run followed a fresh server launch and two full warm-up requests, including one at 275 W and factory voltage.

The third result was 5.8% below the second, so all three are included in the main average. The last two alone averaged **85.70 tok/s**, essentially the same as **85.72 tok/s** at 230 W. vLLM completed roughly 25 speculative verification steps per second across all three 275 W runs. The number of tokens accepted per step varied. The result leaves the cause of the first run's lower acceptance unresolved.

### Method

- Same synthetic prompt, temperature 0 and seed 42. Prefix caching was off. The server handled one sequence at a time. The initial two passes used a full warm-up request and 15 seconds between measurements. Each pass ran factory voltage before −35 mV. The second pass reversed the cap order.
- Prompt rate divides input tokens by time to first output. Decode rate measures streamed generation from first to last output. Draft acceptance comes from vLLM counter deltas around the timed request. The generated text hashes differed across runs, so decode tok/s includes variation in the output and speculative acceptance.
- ArcTune verified the voltage and power settings at each cap. Fans were automatic and the clock range was 1,200–2,800 MHz. Energy covers the GPU board only. Every measured request completed with the expected token counts and passed the short correctness checks. No new GPU faults appeared in the kernel log.

## 32K fixed-power comparison · GPU 2

Qwen3.8-27B Uncensored, 4-bit EXL3, one Arc Pro B70 on Linux 7.2.6. Each row averages two runs. The 275 W rows use the factory power limit. At 180 W, −30 mV increased average prompt clocks by 100 MHz and reduced time to first token by 0.63 seconds, with both settings averaging 180.4 W.

| Limit | Offset | Time to first token | Decode tok/s | Total time | Mean W | Wh/request | Prompt / decode clock | Peak GPU / VRAM |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 275 W | 0 mV | 11.99 s | 68.56 | 26.96 s | 274.7 | 2.057 | 2496 / 2692 MHz | 65.5 / 64.0 °C |
| 275 W | −30 mV | 11.81 s | 83.43 | 24.14 s | 275.1 | 1.845 | 2556 / 2750 MHz | 66.5 / 66.0 °C |
| 230 W | 0 mV | 12.91 s | 77.88 | 26.14 s | 230.2 | 1.671 | 2249 / 2456 MHz | 64.0 / 66.0 °C |
| 230 W | −30 mV | 12.61 s | 86.40 | 24.45 s | 230.2 | 1.563 | 2322 / 2526 MHz | 63.5 / 67.0 °C |
| 180 W | 0 mV | 15.19 s | 73.51 | 29.10 s | 180.4 | 1.458 | 1821 / 2062 MHz | 60.0 / 65.0 °C |
| 180 W | −30 mV | 14.56 s | 76.90 | 27.86 s | 180.4 | 1.396 | 1921 / 2143 MHz | 59.5 / 65.0 °C |

Changes with −30 mV at the same power limit. Positive throughput changes mean more tokens per second. Negative time or energy changes mean less per request.

| Limit | Effective prompt throughput | Decode throughput | Total time | Energy per request |
|---:|---:|---:|---:|---:|
| 275 W | +1.5% | +21.7% | −10.4% | −10.3% |
| 230 W | +2.4% | +10.9% | −6.5% | −6.4% |
| 180 W | +4.3% | +4.6% | −4.3% | −4.3% |

[Per-request CSV](benchmarks-32k.csv)

### Why the 230 W runs generated tokens faster

At factory voltage, both 275 W runs processed the prompt in about 12.0 s. Both 230 W runs took about 12.9 s. During generation, the 230 W runs accepted a higher share of speculative draft tokens in the vLLM logs. Accepting more tokens per verification step can increase measured decode throughput even when the GPU runs at a lower clock. With two runs per setting and varying draft acceptance, these measurements cannot isolate the power cap's effect on generation speed. [How vLLM measures draft acceptance](https://docs.vllm.ai/en/latest/features/speculative_decoding/acceptance_metrics/)

| Power limit at factory voltage | Decode, run 1 | Decode, run 2 | Mean decode clock |
|---|---:|---:|---:|
| 275 W | 64.80 tok/s | 72.32 tok/s | 2,692 MHz |
| 230 W | 71.65 tok/s | 84.10 tok/s | 2,456 MHz |

### Method

- 31,744 input and 1,024 output tokens per run at 32,768 total context. Same synthetic prompt, temperature 0, seed 42 and prefix caching disabled. A full request warmed the server before timing. Automatic fans, 1,200–2,800 MHz limits and a 30-second pause between requests.
- vLLM 0.26.1 development build (568afb3a1) with exl3xpu, FP8 KV cache and three-token MTP speculation. GPU 2 was the only device exposed to the server. Token counts, short output checks and voltage and power readback passed. No new GPU faults appeared in the kernel log.
- Effective prompt throughput divides input tokens by time to first output. Decode uses the first-to-last streamed output window. Acceptance of speculative tokens varied, so decode throughput also reflects generation behavior. Prompt throughput and clocks provide the cleaner fixed-work comparison.
- Energy uses the GPU board’s counter across the request. Temperature columns average the peak of each run. Fan speeds and starting temperatures varied. The samples describe this workload on this card.

Prompt token IDs SHA-256: `cba919104d931849268d47f614cfea1bd5a40f709f043cff99a9730a3c20e02d`

## Earlier 126K and dual-GPU measurements

### Performance at a fixed cap

On card A, holding the limit at 275 W and changing only the requested voltage offset from 0 to −50 mV raised mean prompt clocks by 98 MHz. Decode throughput rose 9.5% and the full request finished 3.6% sooner. Mean board draw was 274.7 W and 271.0 W respectively. This pair is a single observation per setting. Starting temperatures differed. The newer 32K series above includes a factory-voltage 230 W control.

### Energy at a lower cap

On card B, moving from factory settings to 230 W and −60 mV used **14.5% less board energy** and took **2.2% longer** per request. At the same cap, going from −50 to −60 mV saved only 0.045 Wh. With three runs per setting, that small difference may be ordinary variation.

![Energy and completion time for card B](images/energy.svg)

[Download the measurements](benchmarks.csv) including time to first output, clocks during both phases and peak memory temperatures. Each row contains a setting average. These are historical development tests using an earlier tuning implementation. They do not validate every ArcTune build or establish safe offsets.

### One card at a time

Qwen3.8-27B EXL3, 126,000 input tokens, 1,024 output tokens, temperature 0 and seed 42. Prompt cache reuse was excluded. The workload included checks before and after inference. Telemetry was sampled at roughly one second intervals. Board energy excludes the rest of the computer. Decode speed covers generation only. Elapsed time includes prompt processing.

#### Card B · three completed requests per setting

| Offset / cap | Mean W | Wh/request | Seconds | Decode tok/s | Prompt MHz | Peak GPU °C |
|---|---:|---:|---:|---:|---:|---:|
| Factory / 275 W | 274.9 | 8.158 | 106.82 | 44.99 | 2,536 | 69 |
| −50 mV / 230 W | 230.0 | 7.023 | 109.91 | 44.36 | 2,435 | 67 |
| −60 mV / 230 W | 230.1 | 6.978 | 109.19 | 44.54 | 2,460 | 67 |

At the two endpoints, completed requests per board kWh rose from about 123 to 143. Both voltage and cap changed.

#### Card A · separate power sweep and repeat series

| Offset / cap | Runs | Mean W | Wh/request | Seconds | Decode tok/s | Prompt MHz | Peak GPU °C |
|---|---:|---:|---:|---:|---:|---:|---:|
| Factory / 275 W | 1 | 274.7 | 8.115 | 106.33 | 43.52 | 2,573 | 69 |
| −50 mV / 275 W | 1 | 271.0 | 7.718 | 102.52 | 47.64 | 2,672 | 70 |
| −50 mV / 250 W | 4 | 250.0 | 7.321 | 105.44 | 46.29 | 2,570 | 68 |
| −50 mV / 230 W | 4 | 230.0 | 6.961 | 108.93 | 44.45 | 2,477 | 67.5 |
| −60 mV / 230 W | 5 | 230.0 | 6.877 | 107.63 | 46.00 | 2,495 | 67.6 |

The first two rows are individual observations from the power sweep. Lower caps combine earlier runs and repeats. Runs were sequential, with at least a minute between the final repeats. Fans were automatic, starting temperatures varied and room temperature was unmeasured. Temperature entries average the peak of each run. Small thermal differences are inconclusive.

**Failures matter.** Card A stalled at −75 mV even at 230 W after passing shorter tests. A repeat at −60 mV and 275 W also failed. Failed jobs have no comparable energy per completed request. The cause was not isolated. Do not copy another board’s offset or factory curve.

### Longer-term use

The tables describe individual inference requests. In multi-day agentic coding and testing, both −50 and −60 mV proved unreliable despite some successful long requests. We found those offsets dependable only with smaller models at contexts up to 32K. This is an observation on our system, not a universal context threshold.

Both B70s remained stable at −35 mV and 230 W across the models we used through 256K context. Larger contexts may work but remain untested. We did not measure the fixed-cap speedup at −35 mV.

### Two cards · separate workload

One completed Linux 7.2.6 run used Qwen3.8-27B FP8 across two B70s with tensor parallelism, FP8 KV cache and speculative decoding. Both cards used 230 W and −60 mV. With 196,608 input and 1,024 output tokens, first output arrived after 167.18 s and completion took 197.73 s. Decode averaged 33.49 tokens/s. Combined board draw averaged 448.4 W and energy totalled 24.63 Wh. GPU peaks were 69 °C and 68 °C.

An earlier attempt hit a software assertion near the context limit. The successful retry increased server capacity to 200,704 tokens with the same request. Different precision, context and software prevent a direct speed comparison with the single-card runs.
