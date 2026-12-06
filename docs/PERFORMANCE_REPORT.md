# Performance Report — NEXUS CHESS AI 1.0.0

Date: 2026-12-06  
Machine: Windows 11 10.0.26300, Intel64 Family 6 Model 154, 12 logical CPUs,
16,071 MB RAM, 1920x1080 @ 1.25 DPI  
Python: 3.12.16  
Chrome: 157.0.8103.81 (external)  
Stockfish: 19 (external, SHA-256 prefix 45bc8e496914)  
Benchmark file: `docs/benchmarks/phase6-100-cycle.json`

## Monitoring and timing

All durations use `time.perf_counter()` (monotonic). Benchmark reports include
minimum, mean, median, p90, p95, p99, maximum, and population standard deviation.

## Phase 5 baseline

One real authorized local-fixture cycle before Phase 6 optimization:

```json
{"observation_ms":169.51,"reconciliation_ms":0.42,"analysis_ms":898.0,
 "validation_ms":0.31,"execution_ms":1791.33,"verification_ms":0.08,
 "total_ms":2859.65,"termination":"MAX_PLIES"}
```

This was with a 0.1 s analysis limit, `click_settle_ms=650`, and startup-cost
included.

## Phase 6 100-cycle benchmark

The benchmark attempted 100 real local-fixture cycles: reset to start, DOM
observation, reconciliation, Stockfish analysis, legal validation, coordinate
mapping, real authorized SendInput execution, and verification.

```text
live_observation              N=100  mean=117.6  median=109.5  p95=154.5
live_reconciliation           N=100  mean=0.5    median=0.4    p95=0.8
live_analysis                 N=100  mean=160.9  median=153.3  p95=156.2
live_validation_mapping       N=100  mean=0.1    median=0.1    p95=0.1
live_execution                N=84   mean=1312.4 median=1302.2 p95=1421.0
live_verification             N=84   mean=55.1   median=54.4   p95=63.3
live_total_cycle              N=84   mean=1724.7 median=1702.4 p95=1851.5
```

Full total-cycle distribution for the 84 completed executions:

| Metric | ms |
| --- | --- |
| Minimum | 1616.0 |
| Mean | 1724.7 |
| Median | 1702.4 |
| p90 | 1792.9 |
| **p95** | **1851.5** |
| p99 | 1958.2 |
| Maximum | 2800.0 |
| StdDev | 131.2 |

**p95 total cycle = 1.85 s**, below the 5 s target for completed local cycles.

### Interference during the 100 attempts

16 execution attempts did not complete a verified move:

- 13 saw the board unchanged after the click sequence (browser/page focus or
  human cursor interference);
- 2 failed pre-execution board detection;
- 1 target pointer verification mismatch.

They were reported as failed samples, not counted as successes. No duplicate
click was issued. The human user was actively using the desktop during part of
the benchmark, which explains the focus/cursor interruptions. After additional
topmost/activation, pre-execution detection retries, and post-move verification
polling, a follow-up 10-cycle run completed **10/10**:

```text
total min 2179.3 | median 2264.3 | p90 2347.1 | p95 2958.1 | max 2958.1 ms
```

## Component benchmarks

From the 100-cycle component run (synthetic/targeted):

| Component | N | Mean ms | p95 ms |
| --- | --- | --- | --- |
| Board detection (synthetic standard board) | 100 | 108.6 | 138.6 |
| Piece recognition (64 squares, local templates) | 100 | 20.0 | 27.0 |
| FEN validation | 100 | 0.4 | 0.6 |
| Position reconciliation | 100 | 0.7 | 1.1 |
| Legal move validation | 100 | 0.1 | 0.1 |
| Coordinate mapping | 100 | 0.1 | 0.2 |

## Optimization evidence

| Change | Before | After |
| --- | --- | --- |
| MSS capture (full 1920x1080) | 24.94 ms mean (new instance each call) | 21.73 ms mean (per-thread reuse) |
| SQLite full-record event save | 12.27 ms mean | 12.02 ms mean event row only; avoids extra JSON/record write per event |
| Window activation/capture | always 150 ms sleep after activation attempt | sleep only when window was not already foreground |
| Post-move verification | one observation; slow-fetch mismatch declared immediately | bounded re-observation/verification without re-click |
| Pre-execution board detection | single attempt | up to 3 activation/capture attempts |

MSS reuse reduced full-HD capture by about 13%. Per-event record persistence was
changed to event-row persistence plus explicit checkpoints; this removes redundant
record serialization on every observer/analysis event.

## Long-running stability

Headless 3-session, 100-cycle observation/analysis run:

```json
{"sessions":3,"cycles":100,"observation_mean_ms":660.68,
 "analysis_mean_ms":100.89,"python_memory_delta_mb":7.07,
 "python_peak_mb":10.49,"engine_ready":true}
```

The browser remained responsive, observer queues were empty at session end, no
observer errors occurred, the persistent engine stayed usable, and Python memory
growth stayed small. A full 30-minute continuous soak was not completed; this is
recorded as a release-candidate limitation.

## Bottlenecks

1. Real mouse execution dominates: ~1.3 s of each successful cycle (click delays,
   move verification, release).
2. First Stockfish analysis includes engine startup/initialization (up to ~0.9 s);
   subsequent analyses are ~150 ms at a 0.15 s limit.
3. Observation is ~0.1-0.17 s on this desktop because of CDP page inspection and
   two-observation stability confirmation.
4. Desktop focus/cursor interference is the main source of non-completed real
   execution attempts; product behavior is fail-safe (no duplicate click).

## Conclusions

- The **completed** full-cycle p95 is 1.85 s, below the 5 s target.
- The target is not a claim that every attempt under active human desktop use
  completes; 84/100 attempts completed under interference and 10/10 completed in
  the controlled follow-up.
- Safety/validation steps were not removed to improve the numbers.
- Release status remains **RELEASE CANDIDATE** because of execution-attempt
  reliability under interference and the missing 30-minute soak.
