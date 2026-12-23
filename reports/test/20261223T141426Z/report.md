# Synthetic test · 100 documents

Intervals use 10,000 paired document resamples. Unsafe accepts include planted source defects. Automated error is undefined with no proposals.

|Policy|Coverage (95% CI)|Unsafe / proposed (95% CI)|Wrong per 1,000 (95% CI)|Rule of three upper bound|Median / p95 ms|
|---|---|---|---|---|---|
|Review all|0.0% [0.0%, 0.0%]|—|0.0 [0.0, 0.0]|—|14.1 / 3345.3|
|Rules|0.0% [0.0%, 0.0%]|—|0.0 [0.0, 0.0]|—|12.4 / 3342.9|
|Local|38.0% [29.0%, 47.0%]|0.0% [0.0%, 0.0%]|0.0 [0.0, 0.0]|7.9%|14.1 / 3345.3|
|Fallback|38.0% [29.0%, 47.0%]|0.0% [0.0%, 0.0%]|0.0 [0.0, 0.0]|7.9%|14.4 / 3345.7|
|Consensus|0.0% [0.0%, 0.0%]|—|0.0 [0.0, 0.0]|—|14.4 / 3345.7|
|Quality gate|38.0% [29.0%, 47.0%]|0.0% [0.0%, 0.0%]|0.0 [0.0, 0.0]|7.9%|14.1 / 3345.3|

![Coverage vs error](plot.svg)

All routes use local compute. Intervals can overlap and coincident points share a location. A zero-error bootstrap can be degenerate. Use the rule-of-three column as a rough upper bound. No estimate of human throughput. Latency includes ingestion and selected pipeline stages, excluding shared bank setup, UI and review.
