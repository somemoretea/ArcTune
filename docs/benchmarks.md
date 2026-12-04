# Arc Pro B70 inference measurements

## Performance at a fixed cap

On card A, holding the limit at 275 W and changing only the requested voltage offset from 0 to −50 mV raised mean prompt clocks by 98 MHz. Decode throughput rose 9.5% and the full request finished 3.6% sooner. Mean board draw was 274.7 W and 271.0 W respectively. This pair is a single observation per setting. Starting temperatures differed. We have no equivalent factory-voltage control at 230 W.

## Energy at a lower cap

On card B, moving from factory settings to 230 W and −60 mV used **14.5% less board energy** and took **2.2% longer** per request. At the same cap, going from −50 to −60 mV saved only 0.045 Wh. With three runs per setting, that small difference may be ordinary variation.

![Energy and completion time for card B](images/energy.svg)

[Download the measurements](benchmarks.csv) including time to first output, clocks during both phases and peak memory temperatures. Each row contains a setting average. These are historical development tests using an earlier tuning implementation. They do not validate every ArcTune build or establish safe offsets.

## One card at a time

Qwen3.8-27B EXL3, 126,000 input tokens, 1,024 output tokens, temperature 0 and seed 42. Prompt cache reuse was excluded. The workload included checks before and after inference. Telemetry was sampled at roughly one second intervals. Board energy excludes the rest of the computer. Decode speed covers generation only. Elapsed time includes prompt processing.

### Card B · three completed requests per setting

| Offset / cap | Mean W | Wh/request | Seconds | Decode tok/s | Prompt MHz | Peak GPU °C |
|---|---:|---:|---:|---:|---:|---:|
| Factory / 275 W | 274.9 | 8.158 | 106.82 | 44.99 | 2,536 | 69 |
| −50 mV / 230 W | 230.0 | 7.023 | 109.91 | 44.36 | 2,435 | 67 |
| −60 mV / 230 W | 230.1 | 6.978 | 109.19 | 44.54 | 2,460 | 67 |

At the two endpoints, completed requests per board kWh rose from about 123 to 143. Both voltage and cap changed.

### Card A · separate power sweep and repeat series

| Offset / cap | Runs | Mean W | Wh/request | Seconds | Decode tok/s | Prompt MHz | Peak GPU °C |
|---|---:|---:|---:|---:|---:|---:|---:|
| Factory / 275 W | 1 | 274.7 | 8.115 | 106.33 | 43.52 | 2,573 | 69 |
| −50 mV / 275 W | 1 | 271.0 | 7.718 | 102.52 | 47.64 | 2,672 | 70 |
| −50 mV / 250 W | 4 | 250.0 | 7.321 | 105.44 | 46.29 | 2,570 | 68 |
| −50 mV / 230 W | 4 | 230.0 | 6.961 | 108.93 | 44.45 | 2,477 | 67.5 |
| −60 mV / 230 W | 5 | 230.0 | 6.877 | 107.63 | 46.00 | 2,495 | 67.6 |

The first two rows are individual observations from the power sweep. Lower caps combine earlier runs and repeats. Runs were sequential, with at least a minute between the final repeats. Fans were automatic, starting temperatures varied and room temperature was unmeasured. Temperature entries average the peak of each run. Small thermal differences are inconclusive.

**Failures matter.** Card A stalled at −75 mV even at 230 W after passing shorter tests. A repeat at −60 mV and 275 W also failed. Failed jobs have no comparable energy per completed request. The cause was not isolated. Do not copy another board’s offset or factory curve.

## Longer-term use

The tables describe individual inference requests. In multi-day agentic coding and testing, both −50 and −60 mV proved unreliable despite some successful long requests. We found those offsets dependable only with smaller models at contexts up to 32K. This is an observation on our system, not a universal context threshold.

Both B70s remained stable at −35 mV and 230 W across the models we used through 256K context. Larger contexts may work but remain untested. We did not measure the fixed-cap speedup at −35 mV.

## Two cards · separate workload

One completed Linux 7.2.6 run used Qwen3.8-27B FP8 across two B70s with tensor parallelism, FP8 KV cache and speculative decoding. Both cards used 230 W and −60 mV. With 196,608 input and 1,024 output tokens, first output arrived after 167.18 s and completion took 197.73 s. Decode averaged 33.49 tokens/s. Combined board draw averaged 448.4 W and energy totalled 24.63 Wh. GPU peaks were 69 °C and 68 °C.

An earlier attempt hit a software assertion near the context limit. The successful retry increased server capacity to 200,704 tokens with the same request. Different precision, context and software prevent a direct speed comparison with the single-card runs.
