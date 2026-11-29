# E03C-B2 Holdout Results (Synthetic Benchmark, 2025, Attempt 1)

Generated from the saved `attempts/001/results.json` and `prediction_checks.json`; do not edit by hand. All data is invented and forecast skill is built into it, so **nothing here is real-world accuracy**. Lower is better. Changes are model ÷ baseline − 1, so **negative favours the model**. Errors are forecast − actual. Interpretation is in the [milestone record](../../../milestones/enterprise/e03c-b2-holdout-evaluation.md).

## Primary score

Mean over 12 target months of the three-region mean MASE, with the frozen scale.

| Task | Ridge | Persistence (change) | Daily seasonal-naive (change) | Weekly seasonal-naive (change) | Primary comparator |
| --- | --- | --- | --- | --- | --- |
| demand/day_ahead | 0.5457 | 5.8946 (-90.7%) | 1.9381 (-71.8%) | 0.9913 (-44.9%) | Weekly seasonal-naive |
| demand/week_ahead | 0.6029 | 5.8386 (-89.7%) | 1.7077 (-64.7%) | 1.0343 (-41.7%) | Weekly seasonal-naive |
| solar/day_ahead | 0.3518 | 2.9646 (-88.1%) | 0.9059 (-61.2%) | 0.9128 (-61.5%) | Daily seasonal-naive |
| solar/week_ahead | 0.4674 | 2.9654 (-84.2%) | 0.9222 (-49.3%) | 0.9493 (-50.8%) | Daily seasonal-naive |
| wind/day_ahead | 0.3274 | 0.9645 (-66.0%) | 0.9727 (-66.3%) | 1.1091 (-70.5%) | Persistence |
| wind/week_ahead | 0.4734 | 1.0763 (-56.0%) | 1.0658 (-55.6%) | 1.0949 (-56.8%) | Persistence |

## Pooled MAE ratio

Three-region mean of each region's pooled model MAE ÷ baseline MAE.

| Task | Persistence | Daily seasonal-naive | Weekly seasonal-naive |
| --- | --- | --- | --- |
| demand/day_ahead | 0.093 | 0.283 | 0.551 |
| demand/week_ahead | 0.104 | 0.354 | 0.583 |
| solar/day_ahead | 0.118 | 0.388 | 0.385 |
| solar/week_ahead | 0.158 | 0.507 | 0.492 |
| wind/day_ahead | 0.338 | 0.336 | 0.296 |
| wind/week_ahead | 0.440 | 0.444 | 0.433 |

## Regional performance

MAE, RMSE and bias in MW, pooled over all evaluation points. Regional MASE is the mean of 12 monthly values.

### demand/day_ahead

358 origins; 17,184 points per region.

| Region | Method | MAE | RMSE | MASE | Bias | Ridge MAE change | Ridge RMSE change | Ridge MASE change |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| GRID-EAST | Ridge (frozen) | 0.1713 | 0.2256 | 0.5475 | -0.0024 |  |  |  |
| GRID-EAST | Persistence | 1.8190 | 2.2106 | 5.8438 | -0.9542 | -90.6% | -89.8% | -90.6% |
| GRID-EAST | Daily seasonal-naive | 0.5643 | 0.7930 | 1.8074 | -0.0046 | -69.6% | -71.5% | -69.7% |
| GRID-EAST | Weekly seasonal-naive | 0.3006 | 0.4216 | 0.9615 | -0.0060 | -43.0% | -46.5% | -43.1% |
| GRID-NORTH | Ridge (frozen) | 0.1570 | 0.2061 | 0.5520 | +0.0028 |  |  |  |
| GRID-NORTH | Persistence | 1.6958 | 2.0591 | 5.9799 | -0.8885 | -90.7% | -90.0% | -90.8% |
| GRID-NORTH | Daily seasonal-naive | 0.5794 | 0.8122 | 2.0398 | -0.0023 | -72.9% | -74.6% | -72.9% |
| GRID-NORTH | Weekly seasonal-naive | 0.2892 | 0.4055 | 1.0146 | -0.0043 | -45.7% | -49.2% | -45.6% |
| GRID-SOUTH | Ridge (frozen) | 0.1433 | 0.1903 | 0.5376 | -0.0188 |  |  |  |
| GRID-SOUTH | Persistence | 1.5553 | 1.8866 | 5.8602 | -0.8060 | -90.8% | -89.9% | -90.8% |
| GRID-SOUTH | Daily seasonal-naive | 0.5231 | 0.7343 | 1.9671 | -0.0016 | -72.6% | -74.1% | -72.7% |
| GRID-SOUTH | Weekly seasonal-naive | 0.2657 | 0.3750 | 0.9978 | -0.0032 | -46.1% | -49.3% | -46.1% |

### demand/week_ahead

358 origins; 120,288 points per region.

| Region | Method | MAE | RMSE | MASE | Bias | Ridge MAE change | Ridge RMSE change | Ridge MASE change |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| GRID-EAST | Ridge (frozen) | 0.1887 | 0.2481 | 0.6026 | -0.0103 |  |  |  |
| GRID-EAST | Persistence | 1.8045 | 2.1818 | 5.7939 | -0.9549 | -89.5% | -88.6% | -89.6% |
| GRID-EAST | Daily seasonal-naive | 0.5010 | 0.7255 | 1.6036 | -0.0053 | -62.3% | -65.8% | -62.4% |
| GRID-EAST | Weekly seasonal-naive | 0.3161 | 0.4467 | 1.0113 | -0.0061 | -40.3% | -44.5% | -40.4% |
| GRID-NORTH | Ridge (frozen) | 0.1764 | 0.2314 | 0.6203 | +0.0012 |  |  |  |
| GRID-NORTH | Persistence | 1.6799 | 2.0268 | 5.9204 | -0.8876 | -89.5% | -88.6% | -89.5% |
| GRID-NORTH | Daily seasonal-naive | 0.5082 | 0.7338 | 1.7876 | -0.0015 | -65.3% | -68.5% | -65.3% |
| GRID-NORTH | Weekly seasonal-naive | 0.3000 | 0.4230 | 1.0543 | -0.0021 | -41.2% | -45.3% | -41.2% |
| GRID-SOUTH | Ridge (frozen) | 0.1560 | 0.2079 | 0.5857 | -0.0242 |  |  |  |
| GRID-SOUTH | Persistence | 1.5412 | 1.8572 | 5.8014 | -0.8049 | -89.9% | -88.8% | -89.9% |
| GRID-SOUTH | Daily seasonal-naive | 0.4609 | 0.6704 | 1.7321 | -0.0005 | -66.2% | -69.0% | -66.2% |
| GRID-SOUTH | Weekly seasonal-naive | 0.2762 | 0.3933 | 1.0373 | -0.0008 | -43.5% | -47.1% | -43.5% |

### solar/day_ahead

358 origins; 17,184 points per region.

| Region | Method | MAE | RMSE | MASE | Bias | Ridge MAE change | Ridge RMSE change | Ridge MASE change |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| GRID-EAST | Ridge (frozen) | 0.0757 | 0.1524 | 0.3543 | -0.0047 |  |  |  |
| GRID-EAST | Persistence | 0.6335 | 0.9919 | 2.9628 | -0.4128 | -88.0% | -84.6% | -88.0% |
| GRID-EAST | Daily seasonal-naive | 0.1892 | 0.4055 | 0.8851 | +0.0001 | -60.0% | -62.4% | -60.0% |
| GRID-EAST | Weekly seasonal-naive | 0.1938 | 0.4043 | 0.9061 | -0.0002 | -60.9% | -62.3% | -60.9% |
| GRID-NORTH | Ridge (frozen) | 0.0537 | 0.1076 | 0.3601 | +0.0030 |  |  |  |
| GRID-NORTH | Persistence | 0.4480 | 0.7175 | 2.9935 | -0.3047 | -88.0% | -85.0% | -88.0% |
| GRID-NORTH | Daily seasonal-naive | 0.1361 | 0.2987 | 0.9092 | +0.0000 | -60.5% | -64.0% | -60.4% |
| GRID-NORTH | Weekly seasonal-naive | 0.1354 | 0.2885 | 0.9042 | -0.0002 | -60.3% | -62.7% | -60.2% |
| GRID-SOUTH | Ridge (frozen) | 0.0458 | 0.0904 | 0.3408 | +0.0036 |  |  |  |
| GRID-SOUTH | Persistence | 0.3956 | 0.6278 | 2.9376 | -0.2803 | -88.4% | -85.6% | -88.4% |
| GRID-SOUTH | Daily seasonal-naive | 0.1243 | 0.2644 | 0.9233 | +0.0002 | -63.1% | -65.8% | -63.1% |
| GRID-SOUTH | Weekly seasonal-naive | 0.1249 | 0.2583 | 0.9281 | +0.0001 | -63.3% | -65.0% | -63.3% |

### solar/week_ahead

358 origins; 120,288 points per region.

| Region | Method | MAE | RMSE | MASE | Bias | Ridge MAE change | Ridge RMSE change | Ridge MASE change |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| GRID-EAST | Ridge (frozen) | 0.0983 | 0.2083 | 0.4602 | -0.0146 |  |  |  |
| GRID-EAST | Persistence | 0.6337 | 0.9929 | 2.9629 | -0.4124 | -84.5% | -79.0% | -84.5% |
| GRID-EAST | Daily seasonal-naive | 0.1952 | 0.4105 | 0.9132 | +0.0004 | -49.6% | -49.3% | -49.6% |
| GRID-EAST | Weekly seasonal-naive | 0.2016 | 0.4167 | 0.9426 | +0.0002 | -51.2% | -50.0% | -51.2% |
| GRID-NORTH | Ridge (frozen) | 0.0702 | 0.1453 | 0.4694 | -0.0055 |  |  |  |
| GRID-NORTH | Persistence | 0.4482 | 0.7178 | 2.9944 | -0.3046 | -84.3% | -79.8% | -84.3% |
| GRID-NORTH | Daily seasonal-naive | 0.1383 | 0.2962 | 0.9240 | +0.0001 | -49.2% | -51.0% | -49.2% |
| GRID-NORTH | Weekly seasonal-naive | 0.1411 | 0.2967 | 0.9426 | -0.0000 | -50.3% | -51.0% | -50.2% |
| GRID-SOUTH | Ridge (frozen) | 0.0636 | 0.1329 | 0.4726 | -0.0055 |  |  |  |
| GRID-SOUTH | Persistence | 0.3958 | 0.6284 | 2.9388 | -0.2801 | -83.9% | -78.8% | -83.9% |
| GRID-SOUTH | Daily seasonal-naive | 0.1250 | 0.2618 | 0.9294 | +0.0003 | -49.1% | -49.2% | -49.1% |
| GRID-SOUTH | Weekly seasonal-naive | 0.1296 | 0.2655 | 0.9626 | +0.0003 | -50.9% | -49.9% | -50.9% |

### wind/day_ahead

358 origins; 17,184 points per region.

| Region | Method | MAE | RMSE | MASE | Bias | Ridge MAE change | Ridge RMSE change | Ridge MASE change |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| GRID-EAST | Ridge (frozen) | 0.2065 | 0.2927 | 0.3337 | -0.0131 |  |  |  |
| GRID-EAST | Persistence | 0.5967 | 0.7966 | 0.9589 | +0.0134 | -65.4% | -63.3% | -65.2% |
| GRID-EAST | Daily seasonal-naive | 0.5970 | 0.7917 | 0.9626 | +0.0004 | -65.4% | -63.0% | -65.3% |
| GRID-EAST | Weekly seasonal-naive | 0.6617 | 0.8596 | 1.0702 | +0.0052 | -68.8% | -65.9% | -68.8% |
| GRID-NORTH | Ridge (frozen) | 0.1713 | 0.2569 | 0.3109 | -0.0021 |  |  |  |
| GRID-NORTH | Persistence | 0.5105 | 0.7029 | 0.9231 | -0.0013 | -66.4% | -63.5% | -66.3% |
| GRID-NORTH | Daily seasonal-naive | 0.5134 | 0.6985 | 0.9322 | -0.0004 | -66.6% | -63.2% | -66.7% |
| GRID-NORTH | Weekly seasonal-naive | 0.5877 | 0.7902 | 1.0746 | +0.0035 | -70.9% | -67.5% | -71.1% |
| GRID-SOUTH | Ridge (frozen) | 0.2729 | 0.4026 | 0.3378 | -0.0158 |  |  |  |
| GRID-SOUTH | Persistence | 0.8209 | 1.1149 | 1.0114 | +0.0226 | -66.8% | -63.9% | -66.6% |
| GRID-SOUTH | Daily seasonal-naive | 0.8286 | 1.1203 | 1.0233 | +0.0042 | -67.1% | -64.1% | -67.0% |
| GRID-SOUTH | Weekly seasonal-naive | 0.9548 | 1.2617 | 1.1825 | +0.0098 | -71.4% | -68.1% | -71.4% |

### wind/week_ahead

358 origins; 120,288 points per region.

| Region | Method | MAE | RMSE | MASE | Bias | Ridge MAE change | Ridge RMSE change | Ridge MASE change |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| GRID-EAST | Ridge (frozen) | 0.2940 | 0.4019 | 0.4760 | -0.0181 |  |  |  |
| GRID-EAST | Persistence | 0.6501 | 0.8536 | 1.0506 | +0.0014 | -54.8% | -52.9% | -54.7% |
| GRID-EAST | Daily seasonal-naive | 0.6443 | 0.8408 | 1.0418 | -0.0117 | -54.4% | -52.2% | -54.3% |
| GRID-EAST | Weekly seasonal-naive | 0.6573 | 0.8512 | 1.0630 | -0.0080 | -55.3% | -52.8% | -55.2% |
| GRID-NORTH | Ridge (frozen) | 0.2511 | 0.3638 | 0.4583 | -0.0072 |  |  |  |
| GRID-NORTH | Persistence | 0.5698 | 0.7722 | 1.0377 | -0.0115 | -55.9% | -52.9% | -55.8% |
| GRID-NORTH | Daily seasonal-naive | 0.5628 | 0.7595 | 1.0272 | -0.0107 | -55.4% | -52.1% | -55.4% |
| GRID-NORTH | Weekly seasonal-naive | 0.5846 | 0.7845 | 1.0675 | -0.0079 | -57.0% | -53.6% | -57.1% |
| GRID-SOUTH | Ridge (frozen) | 0.3924 | 0.5603 | 0.4861 | -0.0420 |  |  |  |
| GRID-SOUTH | Persistence | 0.9215 | 1.2292 | 1.1407 | +0.0062 | -57.4% | -54.4% | -57.4% |
| GRID-SOUTH | Daily seasonal-naive | 0.9113 | 1.2165 | 1.1283 | -0.0122 | -56.9% | -53.9% | -56.9% |
| GRID-SOUTH | Weekly seasonal-naive | 0.9318 | 1.2377 | 1.1542 | -0.0078 | -57.9% | -54.7% | -57.9% |

## Monthly performance

**Only the three-region mean MASE is saved by month.** December has 24 origins.

### demand/day_ahead

| Month | Ridge (frozen) | Persistence | Daily seasonal-naive | Weekly seasonal-naive | Ridge vs best baseline that month |
| --- | --- | --- | --- | --- | --- |
| 2025-01 | 0.7487 | 7.2017 | 2.1222 | 1.9088 | -60.8% |
| 2025-02 | 0.5904 | 7.0563 | 2.1190 | 0.9346 | -36.8% |
| 2025-03 | 0.5586 | 6.7300 | 2.2465 | 0.9762 | -42.8% |
| 2025-04 | 0.5412 | 5.6180 | 2.0592 | 1.0556 | -48.7% |
| 2025-05 | 0.4934 | 5.2060 | 1.8582 | 0.8759 | -43.7% |
| 2025-06 | 0.4630 | 5.1199 | 1.6964 | 0.7456 | -37.9% |
| 2025-07 | 0.5824 | 4.9505 | 1.6909 | 0.7598 | -23.3% |
| 2025-08 | 0.4730 | 4.9172 | 1.7907 | 0.5964 | -20.7% |
| 2025-09 | 0.4781 | 5.0667 | 1.7410 | 0.6463 | -26.0% |
| 2025-10 | 0.5237 | 5.3115 | 1.7812 | 1.1417 | -54.1% |
| 2025-11 | 0.5198 | 6.4587 | 1.9654 | 1.1484 | -54.7% |
| 2025-12 | 0.5763 | 7.0993 | 2.1866 | 1.1061 | -47.9% |

### demand/week_ahead

| Month | Ridge (frozen) | Persistence | Daily seasonal-naive | Weekly seasonal-naive | Ridge vs best baseline that month |
| --- | --- | --- | --- | --- | --- |
| 2025-01 | 0.8431 | 7.2310 | 2.3108 | 2.0180 | -58.2% |
| 2025-02 | 0.6869 | 7.0827 | 1.7886 | 0.9994 | -31.3% |
| 2025-03 | 0.6048 | 6.6318 | 1.9210 | 1.1188 | -45.9% |
| 2025-04 | 0.5548 | 5.5084 | 1.6990 | 0.9832 | -43.6% |
| 2025-05 | 0.5440 | 5.1243 | 1.5729 | 0.8985 | -39.5% |
| 2025-06 | 0.5386 | 4.9952 | 1.4519 | 0.8040 | -33.0% |
| 2025-07 | 0.5460 | 4.8667 | 1.4351 | 0.7267 | -24.9% |
| 2025-08 | 0.5069 | 4.8764 | 1.4205 | 0.6132 | -17.3% |
| 2025-09 | 0.5167 | 4.9858 | 1.4848 | 0.6531 | -20.9% |
| 2025-10 | 0.6249 | 5.2472 | 1.7327 | 1.1624 | -46.2% |
| 2025-11 | 0.6519 | 6.7654 | 1.7587 | 1.2422 | -47.5% |
| 2025-12 | 0.6157 | 6.7481 | 1.9170 | 1.1924 | -48.4% |

### solar/day_ahead

| Month | Ridge (frozen) | Persistence | Daily seasonal-naive | Weekly seasonal-naive | Ridge vs best baseline that month |
| --- | --- | --- | --- | --- | --- |
| 2025-01 | 0.1319 | 0.8801 | 0.2460 | 0.2349 | -43.9% |
| 2025-02 | 0.2020 | 1.5264 | 0.5257 | 0.4989 | -59.5% |
| 2025-03 | 0.2805 | 2.5906 | 0.8875 | 0.8509 | -67.0% |
| 2025-04 | 0.4816 | 4.0911 | 1.1339 | 1.0875 | -55.7% |
| 2025-05 | 0.5506 | 4.5350 | 1.9943 | 1.9475 | -71.7% |
| 2025-06 | 0.6122 | 5.1309 | 1.6452 | 1.5702 | -61.0% |
| 2025-07 | 0.6165 | 5.9703 | 0.8072 | 0.8686 | -23.6% |
| 2025-08 | 0.5487 | 4.3086 | 1.5263 | 1.5259 | -64.0% |
| 2025-09 | 0.3281 | 2.9264 | 1.0167 | 1.0926 | -67.7% |
| 2025-10 | 0.2160 | 1.9020 | 0.5814 | 0.7135 | -62.9% |
| 2025-11 | 0.1427 | 1.0011 | 0.3155 | 0.3683 | -54.8% |
| 2025-12 | 0.1104 | 0.7132 | 0.1907 | 0.1949 | -42.1% |

### solar/week_ahead

| Month | Ridge (frozen) | Persistence | Daily seasonal-naive | Weekly seasonal-naive | Ridge vs best baseline that month |
| --- | --- | --- | --- | --- | --- |
| 2025-01 | 0.1651 | 0.9375 | 0.2506 | 0.2601 | -34.1% |
| 2025-02 | 0.2652 | 1.5677 | 0.5185 | 0.5253 | -48.9% |
| 2025-03 | 0.4471 | 2.7332 | 0.9483 | 0.9691 | -52.8% |
| 2025-04 | 0.6232 | 4.1319 | 1.3091 | 1.2331 | -49.5% |
| 2025-05 | 0.8043 | 4.6714 | 1.9480 | 1.9170 | -58.0% |
| 2025-06 | 0.8314 | 5.2586 | 1.6229 | 1.5758 | -47.2% |
| 2025-07 | 0.8290 | 5.8809 | 0.9156 | 0.9524 | -9.5% |
| 2025-08 | 0.6461 | 4.2204 | 1.3582 | 1.5779 | -52.4% |
| 2025-09 | 0.4513 | 2.7718 | 1.0540 | 1.0825 | -57.2% |
| 2025-10 | 0.2719 | 1.7789 | 0.6333 | 0.7322 | -57.1% |
| 2025-11 | 0.1553 | 0.9517 | 0.3155 | 0.3670 | -50.8% |
| 2025-12 | 0.1190 | 0.6806 | 0.1925 | 0.1989 | -38.2% |

### wind/day_ahead

| Month | Ridge (frozen) | Persistence | Daily seasonal-naive | Weekly seasonal-naive | Ridge vs best baseline that month |
| --- | --- | --- | --- | --- | --- |
| 2025-01 | 0.4328 | 1.0903 | 1.1131 | 1.2239 | -60.3% |
| 2025-02 | 0.3360 | 0.8264 | 0.8333 | 1.0296 | -59.3% |
| 2025-03 | 0.3533 | 1.1874 | 1.1358 | 1.2392 | -68.9% |
| 2025-04 | 0.3954 | 1.1637 | 1.2062 | 1.3984 | -66.0% |
| 2025-05 | 0.2926 | 0.9075 | 0.9927 | 1.0392 | -67.8% |
| 2025-06 | 0.2618 | 0.7091 | 0.7706 | 0.7707 | -63.1% |
| 2025-07 | 0.2442 | 0.7275 | 0.7018 | 0.8523 | -65.2% |
| 2025-08 | 0.2132 | 0.6305 | 0.6478 | 0.8146 | -66.2% |
| 2025-09 | 0.2537 | 0.8663 | 0.7792 | 0.6883 | -63.1% |
| 2025-10 | 0.3592 | 1.1525 | 1.0653 | 1.1914 | -66.3% |
| 2025-11 | 0.3356 | 1.1694 | 1.1040 | 1.3141 | -69.6% |
| 2025-12 | 0.4516 | 1.1431 | 1.3223 | 1.7474 | -60.5% |

### wind/week_ahead

| Month | Ridge (frozen) | Persistence | Daily seasonal-naive | Weekly seasonal-naive | Ridge vs best baseline that month |
| --- | --- | --- | --- | --- | --- |
| 2025-01 | 0.6075 | 1.1969 | 1.2029 | 1.1887 | -48.9% |
| 2025-02 | 0.5192 | 0.9212 | 0.9451 | 1.0734 | -43.6% |
| 2025-03 | 0.5017 | 1.2394 | 1.1688 | 1.2360 | -57.1% |
| 2025-04 | 0.5311 | 1.1982 | 1.2192 | 1.3100 | -55.7% |
| 2025-05 | 0.4235 | 1.0401 | 1.0052 | 1.0308 | -57.9% |
| 2025-06 | 0.3710 | 0.8132 | 0.8300 | 0.8085 | -54.1% |
| 2025-07 | 0.3531 | 0.8107 | 0.8018 | 0.8509 | -56.0% |
| 2025-08 | 0.2945 | 0.6967 | 0.7181 | 0.7712 | -57.7% |
| 2025-09 | 0.3958 | 0.8798 | 0.8246 | 0.7733 | -48.8% |
| 2025-10 | 0.4953 | 1.2687 | 1.2076 | 1.1736 | -57.8% |
| 2025-11 | 0.4807 | 1.2219 | 1.2197 | 1.2468 | -60.6% |
| 2025-12 | 0.7079 | 1.6293 | 1.6460 | 1.6753 | -56.6% |

## Paired origin-level comparisons

Mean paired absolute-error difference per origin (ridge − baseline), scaled by the frozen MASE scale. Negative favours ridge. 95% moving-block bootstrap intervals; 18 comparisons with no multiplicity adjustment. Origins are not independent.

| Task | Baseline | Mean | 14-origin interval | 28-origin interval | Median | P10 | P90 | Origins won | Autocorrelation 1/6/7/14 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| demand/day_ahead | Persistence | -5.320 | -5.620 to -4.970 | -5.672 to -4.802 | -4.979 | -7.390 | -3.596 | 100.0% | 0.52 / 0.46 / 0.88 / 0.84 |
| demand/day_ahead | Daily seasonal-naive | -1.387 | -1.469 to -1.302 | -1.469 to -1.281 | -1.481 | -2.766 | -0.085 | 95.5% | -0.00 / -0.07 / 0.73 / 0.70 |
| demand/day_ahead | Weekly seasonal-naive | -0.445 | -0.560 to -0.330 | -0.558 to -0.304 | -0.275 | -1.097 | 0.035 | 86.0% | 0.62 / 0.11 / 0.06 / 0.10 |
| demand/week_ahead | Persistence | -5.211 | -5.510 to -4.855 | -5.559 to -4.696 | -5.206 | -6.637 | -3.994 | 100.0% | 0.78 / 0.67 / 0.85 / 0.80 |
| demand/week_ahead | Daily seasonal-naive | -1.102 | -1.166 to -1.022 | -1.170 to -1.002 | -0.971 | -1.746 | -0.605 | 100.0% | 0.42 / 0.20 / 0.35 / 0.44 |
| demand/week_ahead | Weekly seasonal-naive | -0.430 | -0.532 to -0.317 | -0.530 to -0.285 | -0.337 | -0.890 | -0.068 | 97.2% | 0.94 / 0.38 / 0.29 / 0.28 |
| solar/day_ahead | Persistence | -2.660 | -3.314 to -2.109 | -3.621 to -1.993 | -2.368 | -5.284 | -0.654 | 100.0% | 0.86 / 0.76 / 0.78 / 0.71 |
| solar/day_ahead | Daily seasonal-naive | -0.564 | -0.736 to -0.428 | -0.817 to -0.411 | -0.368 | -1.525 | -0.002 | 89.9% | 0.34 / 0.29 / 0.34 / 0.20 |
| solar/day_ahead | Weekly seasonal-naive | -0.572 | -0.744 to -0.451 | -0.820 to -0.433 | -0.382 | -1.515 | 0.020 | 88.5% | 0.32 / 0.28 / 0.38 / 0.19 |
| solar/week_ahead | Persistence | -2.543 | -3.163 to -2.029 | -3.463 to -1.908 | -2.401 | -4.829 | -0.639 | 100.0% | 0.99 / 0.92 / 0.91 / 0.84 |
| solar/week_ahead | Daily seasonal-naive | -0.463 | -0.611 to -0.353 | -0.676 to -0.336 | -0.343 | -1.066 | -0.049 | 95.5% | 0.65 / 0.47 / 0.49 / 0.38 |
| solar/week_ahead | Weekly seasonal-naive | -0.491 | -0.638 to -0.382 | -0.697 to -0.372 | -0.438 | -1.049 | -0.060 | 96.9% | 0.89 / 0.68 / 0.64 / 0.45 |
| wind/day_ahead | Persistence | -0.637 | -0.725 to -0.541 | -0.737 to -0.538 | -0.415 | -1.636 | -0.056 | 94.1% | 0.16 / 0.05 / -0.02 / 0.04 |
| wind/day_ahead | Daily seasonal-naive | -0.642 | -0.720 to -0.555 | -0.721 to -0.542 | -0.520 | -1.404 | -0.100 | 95.8% | 0.30 / 0.06 / -0.00 / 0.02 |
| wind/day_ahead | Weekly seasonal-naive | -0.773 | -0.868 to -0.659 | -0.863 to -0.635 | -0.549 | -1.803 | -0.113 | 97.2% | 0.38 / 0.13 / 0.31 / 0.01 |
| wind/week_ahead | Persistence | -0.599 | -0.669 to -0.505 | -0.668 to -0.493 | -0.436 | -1.378 | -0.124 | 97.5% | 0.31 / 0.07 / 0.05 / 0.06 |
| wind/week_ahead | Daily seasonal-naive | -0.587 | -0.652 to -0.501 | -0.649 to -0.488 | -0.477 | -1.074 | -0.189 | 98.3% | 0.48 / 0.13 / 0.11 / 0.02 |
| wind/week_ahead | Weekly seasonal-naive | -0.616 | -0.683 to -0.532 | -0.683 to -0.519 | -0.570 | -0.998 | -0.264 | 99.7% | 0.79 / 0.26 / 0.26 / 0.10 |

### MW difference by region

Mean and 14-origin-block interval.

| Task | Baseline | GRID-EAST | GRID-NORTH | GRID-SOUTH |
| --- | --- | --- | --- | --- |
| demand/day_ahead | Persistence | -1.648 (-1.747 to -1.533) | -1.539 (-1.624 to -1.439) | -1.412 (-1.490 to -1.324) |
| demand/day_ahead | Daily seasonal-naive | -0.393 (-0.419 to -0.366) | -0.422 (-0.453 to -0.390) | -0.380 (-0.406 to -0.352) |
| demand/day_ahead | Weekly seasonal-naive | -0.129 (-0.167 to -0.092) | -0.132 (-0.164 to -0.100) | -0.122 (-0.159 to -0.086) |
| demand/week_ahead | Persistence | -1.616 (-1.713 to -1.498) | -1.503 (-1.591 to -1.400) | -1.385 (-1.460 to -1.296) |
| demand/week_ahead | Daily seasonal-naive | -0.312 (-0.334 to -0.287) | -0.332 (-0.352 to -0.305) | -0.305 (-0.325 to -0.281) |
| demand/week_ahead | Weekly seasonal-naive | -0.127 (-0.160 to -0.091) | -0.124 (-0.148 to -0.091) | -0.120 (-0.152 to -0.085) |
| solar/day_ahead | Persistence | -0.558 (-0.696 to -0.443) | -0.394 (-0.498 to -0.309) | -0.350 (-0.430 to -0.281) |
| solar/day_ahead | Daily seasonal-naive | -0.113 (-0.149 to -0.087) | -0.082 (-0.110 to -0.061) | -0.078 (-0.102 to -0.060) |
| solar/day_ahead | Weekly seasonal-naive | -0.118 (-0.156 to -0.090) | -0.082 (-0.110 to -0.062) | -0.079 (-0.102 to -0.063) |
| solar/week_ahead | Persistence | -0.535 (-0.665 to -0.429) | -0.378 (-0.479 to -0.296) | -0.332 (-0.407 to -0.270) |
| solar/week_ahead | Daily seasonal-naive | -0.097 (-0.127 to -0.074) | -0.068 (-0.092 to -0.049) | -0.061 (-0.080 to -0.047) |
| solar/week_ahead | Weekly seasonal-naive | -0.103 (-0.135 to -0.080) | -0.071 (-0.095 to -0.054) | -0.066 (-0.085 to -0.052) |
| wind/day_ahead | Persistence | -0.390 (-0.446 to -0.327) | -0.339 (-0.393 to -0.288) | -0.548 (-0.627 to -0.461) |
| wind/day_ahead | Daily seasonal-naive | -0.391 (-0.443 to -0.331) | -0.342 (-0.388 to -0.293) | -0.556 (-0.623 to -0.475) |
| wind/day_ahead | Weekly seasonal-naive | -0.455 (-0.510 to -0.389) | -0.416 (-0.479 to -0.348) | -0.682 (-0.768 to -0.578) |
| wind/week_ahead | Persistence | -0.356 (-0.398 to -0.303) | -0.319 (-0.362 to -0.265) | -0.529 (-0.593 to -0.443) |
| wind/week_ahead | Daily seasonal-naive | -0.350 (-0.390 to -0.300) | -0.312 (-0.353 to -0.261) | -0.519 (-0.579 to -0.437) |
| wind/week_ahead | Weekly seasonal-naive | -0.363 (-0.405 to -0.314) | -0.333 (-0.376 to -0.282) | -0.539 (-0.601 to -0.465) |

## Non-overlapping week-ahead subsets

Scaled mean difference on origins seven days apart (phase = date ordinal modulo 7). Target windows within a subset do not overlap. No interval is computed per subset.

| Task | Baseline | Phase 0 | Phase 1 | Phase 2 | Phase 3 | Phase 4 | Phase 5 | Phase 6 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| demand/week_ahead | Persistence | -6.102 (n=51) | -6.091 (n=51) | -4.850 (n=52) | -4.846 (n=51) | -4.893 (n=51) | -4.852 (n=51) | -4.850 (n=51) |
| demand/week_ahead | Daily seasonal-naive | -1.023 (n=51) | -1.664 (n=51) | -1.509 (n=52) | -0.892 (n=51) | -0.850 (n=51) | -0.877 (n=51) | -0.891 (n=51) |
| demand/week_ahead | Weekly seasonal-naive | -0.427 (n=51) | -0.413 (n=51) | -0.408 (n=52) | -0.438 (n=51) | -0.455 (n=51) | -0.447 (n=51) | -0.426 (n=51) |
| solar/week_ahead | Persistence | -2.569 (n=51) | -2.555 (n=51) | -2.512 (n=52) | -2.537 (n=51) | -2.544 (n=51) | -2.525 (n=51) | -2.559 (n=51) |
| solar/week_ahead | Daily seasonal-naive | -0.473 (n=51) | -0.517 (n=51) | -0.431 (n=52) | -0.452 (n=51) | -0.505 (n=51) | -0.388 (n=51) | -0.473 (n=51) |
| solar/week_ahead | Weekly seasonal-naive | -0.473 (n=51) | -0.505 (n=51) | -0.491 (n=52) | -0.486 (n=51) | -0.510 (n=51) | -0.496 (n=51) | -0.474 (n=51) |
| wind/week_ahead | Persistence | -0.459 (n=51) | -0.547 (n=51) | -0.588 (n=52) | -0.708 (n=51) | -0.626 (n=51) | -0.662 (n=51) | -0.601 (n=51) |
| wind/week_ahead | Daily seasonal-naive | -0.563 (n=51) | -0.501 (n=51) | -0.559 (n=52) | -0.633 (n=51) | -0.623 (n=51) | -0.638 (n=51) | -0.594 (n=51) |
| wind/week_ahead | Weekly seasonal-naive | -0.643 (n=51) | -0.652 (n=51) | -0.625 (n=52) | -0.614 (n=51) | -0.597 (n=51) | -0.586 (n=51) | -0.591 (n=51) |

## Net demand

Demand − solar − wind of each method; ridge uses the frozen ridge solar models, including the day-ahead override. Derived and not clipped. No monthly results or paired intervals are saved.

### day_ahead

| Method | Mean MASE | Ridge change |
| --- | --- | --- |
| Ridge (frozen) | 0.3817 |  |
| Persistence | 2.0424 | -81.3% |
| Daily seasonal-naive | 1.1836 | -67.8% |
| Weekly seasonal-naive | 1.0801 | -64.7% |

| Region | Method | MAE | RMSE | MASE | Bias |
| --- | --- | --- | --- | --- | --- |
| GRID-EAST | Ridge (frozen) | 0.3048 | 0.4024 | 0.3909 | +0.0154 |
| GRID-EAST | Persistence | 1.6503 | 2.0917 | 2.1280 | -0.5548 |
| GRID-EAST | Daily seasonal-naive | 0.9186 | 1.1757 | 1.1771 | -0.0050 |
| GRID-EAST | Weekly seasonal-naive | 0.7903 | 1.0071 | 1.0177 | -0.0110 |
| GRID-NORTH | Ridge (frozen) | 0.2618 | 0.3484 | 0.3789 | +0.0019 |
| GRID-NORTH | Persistence | 1.5249 | 1.9331 | 2.2210 | -0.5825 |
| GRID-NORTH | Daily seasonal-naive | 0.8405 | 1.0875 | 1.2184 | -0.0018 |
| GRID-NORTH | Weekly seasonal-naive | 0.7240 | 0.9254 | 1.0573 | -0.0076 |
| GRID-SOUTH | Ridge (frozen) | 0.3337 | 0.4565 | 0.3753 | -0.0065 |
| GRID-SOUTH | Persistence | 1.5755 | 1.9931 | 1.7781 | -0.5482 |
| GRID-SOUTH | Daily seasonal-naive | 1.0286 | 1.3349 | 1.1553 | -0.0060 |
| GRID-SOUTH | Weekly seasonal-naive | 1.0315 | 1.3355 | 1.1652 | -0.0131 |

### week_ahead

| Method | Mean MASE | Ridge change |
| --- | --- | --- |
| Ridge (frozen) | 0.4991 |  |
| Persistence | 2.0287 | -75.4% |
| Daily seasonal-naive | 1.1997 | -58.4% |
| Weekly seasonal-naive | 1.0723 | -53.4% |

| Region | Method | MAE | RMSE | MASE | Bias |
| --- | --- | --- | --- | --- | --- |
| GRID-EAST | Ridge (frozen) | 0.3911 | 0.5157 | 0.5022 | +0.0224 |
| GRID-EAST | Persistence | 1.6237 | 2.0731 | 2.0940 | -0.5438 |
| GRID-EAST | Daily seasonal-naive | 0.8994 | 1.1538 | 1.1575 | +0.0060 |
| GRID-EAST | Weekly seasonal-naive | 0.7956 | 1.0141 | 1.0253 | +0.0017 |
| GRID-NORTH | Ridge (frozen) | 0.3377 | 0.4543 | 0.4913 | +0.0140 |
| GRID-NORTH | Persistence | 1.5068 | 1.9178 | 2.1942 | -0.5715 |
| GRID-NORTH | Daily seasonal-naive | 0.8322 | 1.0803 | 1.2113 | +0.0091 |
| GRID-NORTH | Weekly seasonal-naive | 0.7193 | 0.9219 | 1.0498 | +0.0058 |
| GRID-SOUTH | Ridge (frozen) | 0.4466 | 0.6119 | 0.5040 | +0.0233 |
| GRID-SOUTH | Persistence | 1.5934 | 2.0261 | 1.7980 | -0.5309 |
| GRID-SOUTH | Daily seasonal-naive | 1.0903 | 1.4004 | 1.2304 | +0.0113 |
| GRID-SOUTH | Weekly seasonal-naive | 1.0102 | 1.3121 | 1.1416 | +0.0067 |

## Physical bounds

Raw ridge forecasts before clipping. Clipped forecasts are what is scored.

| Task | Points | Below zero (largest MW) | Above capacity (largest MW) | Night raw above zero (largest MW) | Demand above feeder firm capacity | MASE raw → clipped |
| --- | --- | --- | --- | --- | --- | --- |
| demand/day_ahead | 51,552 | 0 (0.000) | 0 (0.000) | — | 0 | 0.5457 → 0.5457 |
| demand/week_ahead | 360,864 | 0 (0.000) | 0 (0.000) | — | 0 | 0.6029 → 0.6029 |
| solar/day_ahead | 51,552 | 9,663 (0.023) | 0 (0.000) | 14,982 of 24,510 (0.041) | — | 0.3583 → 0.3518 |
| solar/week_ahead | 360,864 | 68,767 (0.026) | 0 (0.000) | 104,229 of 171,571 (0.034) | — | 0.4734 → 0.4674 |
| wind/day_ahead | 51,552 | 2,486 (0.201) | 0 (0.000) | — | — | 0.3300 → 0.3274 |
| wind/week_ahead | 360,864 | 10,662 (0.424) | 614 (0.627) | — | — | 0.4775 → 0.4734 |

## Failed-fit safeguards

Overall: **PASSED**, checked before outcomes were attached. Zero counts use clipped forecasts. The safeguard's night definition (sun at or below the horizon at mid-interval) differs from the night definition in the bounds table and subgroups.

| Task | Region | Result | Points | Productive | Productive zeros | Zeros outside productive | Night points | Night zeros |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| demand/day_ahead | GRID-EAST | PASS | 17,184 | — | — | — | — | — |
| demand/day_ahead | GRID-NORTH | PASS | 17,184 | — | — | — | — | — |
| demand/day_ahead | GRID-SOUTH | PASS | 17,184 | — | — | — | — | — |
| demand/week_ahead | GRID-EAST | PASS | 120,288 | — | — | — | — | — |
| demand/week_ahead | GRID-NORTH | PASS | 120,288 | — | — | — | — | — |
| demand/week_ahead | GRID-SOUTH | PASS | 120,288 | — | — | — | — | — |
| solar/day_ahead | GRID-EAST | PASS | 17,184 | 5,288 | 0 | 3,068 | 8,528 | 3,053 |
| solar/day_ahead | GRID-NORTH | PASS | 17,184 | 5,246 | 0 | 3,568 | 8,526 | 3,566 |
| solar/day_ahead | GRID-SOUTH | PASS | 17,184 | 5,444 | 0 | 3,028 | 8,538 | 3,026 |
| solar/week_ahead | GRID-EAST | PASS | 120,288 | 36,250 | 0 | 23,093 | 59,708 | 22,989 |
| solar/week_ahead | GRID-NORTH | PASS | 120,288 | 35,806 | 0 | 22,856 | 59,682 | 22,841 |
| solar/week_ahead | GRID-SOUTH | PASS | 120,288 | 36,883 | 0 | 22,829 | 59,766 | 22,807 |
| wind/day_ahead | GRID-EAST | PASS | 17,184 | 14,082 | 0 | 628 | — | — |
| wind/day_ahead | GRID-NORTH | PASS | 17,184 | 14,088 | 0 | 913 | — | — |
| wind/day_ahead | GRID-SOUTH | PASS | 17,184 | 13,641 | 0 | 945 | — | — |
| wind/week_ahead | GRID-EAST | PASS | 120,288 | 92,739 | 0 | 2,803 | — | — |
| wind/week_ahead | GRID-NORTH | PASS | 120,288 | 93,590 | 0 | 3,934 | — | — |
| wind/week_ahead | GRID-SOUTH | PASS | 120,288 | 90,413 | 0 | 3,925 | — | — |

### Point-in-time audit

| Technology | Actual reads | Smallest actual slack (s) | Weather reads | Smallest weather slack (s) |
| --- | --- | --- | --- | --- |
| demand | 4,384,068 | 0.0 | 412,416 | 3600.0 |
| solar | 4,384,068 | 0.0 | 412,416 | 3600.0 |
| wind | 4,384,068 | 0.0 | 412,416 | 3600.0 |

## Ridge subgroups

Pooled by region. The ratio is against the task's primary comparator on the same points. Peak demand depends on outcomes and is diagnostic only. **Night solar ratios are not meaningful**: the comparator's night error is zero or almost zero.

### demand/day_ahead

| Subgroup | Region | Points | MAE | RMSE | Bias | Scaled MAE | Ratio to comparator |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DJF | GRID-EAST | 3,984 | 0.2027 | 0.2675 | -0.0339 | 0.648 | 0.490 |
| DJF | GRID-NORTH | 3,984 | 0.1842 | 0.2380 | +0.0187 | 0.646 | 0.495 |
| DJF | GRID-SOUTH | 3,984 | 0.1713 | 0.2361 | -0.0640 | 0.642 | 0.454 |
| JJA | GRID-EAST | 4,416 | 0.1574 | 0.2120 | -0.0387 | 0.503 | 0.738 |
| JJA | GRID-NORTH | 4,416 | 0.1393 | 0.1783 | -0.0034 | 0.489 | 0.681 |
| JJA | GRID-SOUTH | 4,416 | 0.1409 | 0.1831 | -0.0450 | 0.528 | 0.753 |
| MAM | GRID-EAST | 4,416 | 0.1678 | 0.2157 | +0.0092 | 0.536 | 0.580 |
| MAM | GRID-NORTH | 4,416 | 0.1604 | 0.2150 | -0.0114 | 0.563 | 0.556 |
| MAM | GRID-SOUTH | 4,416 | 0.1317 | 0.1699 | +0.0167 | 0.494 | 0.510 |
| SON | GRID-EAST | 4,368 | 0.1604 | 0.2062 | +0.0514 | 0.512 | 0.540 |
| SON | GRID-NORTH | 4,368 | 0.1467 | 0.1914 | +0.0090 | 0.515 | 0.489 |
| SON | GRID-SOUTH | 4,368 | 0.1320 | 0.1689 | +0.0129 | 0.495 | 0.526 |
| actual_above_training_p90 | GRID-EAST | 1,922 | 0.2740 | 0.3453 | -0.1765 | 0.875 | 0.520 |
| actual_above_training_p90 | GRID-NORTH | 1,797 | 0.2435 | 0.3085 | -0.1581 | 0.855 | 0.477 |
| actual_above_training_p90 | GRID-SOUTH | 1,875 | 0.2397 | 0.3122 | -0.1730 | 0.899 | 0.526 |
| rest_day | GRID-EAST | 4,944 | 0.1512 | 0.2004 | +0.0067 | 0.483 | 0.520 |
| rest_day | GRID-NORTH | 4,944 | 0.1464 | 0.1879 | +0.0055 | 0.514 | 0.564 |
| rest_day | GRID-SOUTH | 4,944 | 0.1456 | 0.1893 | -0.0284 | 0.546 | 0.550 |
| window_with_clock_change | GRID-EAST | 96 | 0.1985 | 0.2464 | -0.0225 | 0.634 | 0.348 |
| window_with_clock_change | GRID-NORTH | 96 | 0.2086 | 0.2509 | -0.0319 | 0.732 | 0.379 |
| window_with_clock_change | GRID-SOUTH | 96 | 0.2283 | 0.2954 | -0.1296 | 0.856 | 0.408 |
| working_day | GRID-EAST | 12,240 | 0.1794 | 0.2350 | -0.0060 | 0.573 | 0.589 |
| working_day | GRID-NORTH | 12,240 | 0.1613 | 0.2131 | +0.0018 | 0.566 | 0.535 |
| working_day | GRID-SOUTH | 12,240 | 0.1424 | 0.1907 | -0.0149 | 0.534 | 0.535 |

### demand/week_ahead

| Subgroup | Region | Points | MAE | RMSE | Bias | Scaled MAE | Ratio to comparator |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DJF | GRID-EAST | 27,888 | 0.2334 | 0.3086 | -0.0403 | 0.746 | 0.516 |
| DJF | GRID-NORTH | 27,888 | 0.2110 | 0.2748 | +0.0111 | 0.741 | 0.525 |
| DJF | GRID-SOUTH | 27,888 | 0.1928 | 0.2649 | -0.0548 | 0.723 | 0.477 |
| JJA | GRID-EAST | 30,912 | 0.1635 | 0.2089 | -0.0308 | 0.522 | 0.743 |
| JJA | GRID-NORTH | 30,912 | 0.1546 | 0.1966 | -0.0054 | 0.543 | 0.730 |
| JJA | GRID-SOUTH | 30,912 | 0.1395 | 0.1765 | -0.0665 | 0.523 | 0.734 |
| MAM | GRID-EAST | 30,912 | 0.1824 | 0.2363 | -0.0170 | 0.583 | 0.600 |
| MAM | GRID-NORTH | 30,912 | 0.1704 | 0.2280 | -0.0200 | 0.598 | 0.577 |
| MAM | GRID-SOUTH | 30,912 | 0.1413 | 0.1847 | +0.0143 | 0.530 | 0.525 |
| SON | GRID-EAST | 30,576 | 0.1796 | 0.2340 | +0.0445 | 0.574 | 0.597 |
| SON | GRID-NORTH | 30,576 | 0.1731 | 0.2237 | +0.0204 | 0.608 | 0.575 |
| SON | GRID-SOUTH | 30,576 | 0.1539 | 0.2000 | +0.0074 | 0.577 | 0.608 |
| actual_above_training_p90 | GRID-EAST | 13,450 | 0.3223 | 0.4049 | -0.2392 | 1.030 | 0.561 |
| actual_above_training_p90 | GRID-NORTH | 12,566 | 0.2754 | 0.3564 | -0.2014 | 0.967 | 0.513 |
| actual_above_training_p90 | GRID-SOUTH | 13,117 | 0.2696 | 0.3522 | -0.2130 | 1.011 | 0.548 |
| rest_day | GRID-EAST | 34,944 | 0.1671 | 0.2167 | -0.0008 | 0.534 | 0.551 |
| rest_day | GRID-NORTH | 34,944 | 0.1625 | 0.2091 | +0.0006 | 0.570 | 0.593 |
| rest_day | GRID-SOUTH | 34,944 | 0.1522 | 0.1982 | -0.0291 | 0.571 | 0.555 |
| window_with_clock_change | GRID-EAST | 4,704 | 0.2122 | 0.2768 | +0.0257 | 0.678 | 0.477 |
| window_with_clock_change | GRID-NORTH | 4,704 | 0.2358 | 0.3010 | -0.0757 | 0.828 | 0.574 |
| window_with_clock_change | GRID-SOUTH | 4,704 | 0.1888 | 0.2478 | -0.0175 | 0.708 | 0.481 |
| working_day | GRID-EAST | 85,344 | 0.1975 | 0.2599 | -0.0142 | 0.631 | 0.614 |
| working_day | GRID-NORTH | 85,344 | 0.1822 | 0.2399 | +0.0015 | 0.639 | 0.586 |
| working_day | GRID-SOUTH | 85,344 | 0.1575 | 0.2117 | -0.0223 | 0.591 | 0.569 |

### solar/day_ahead

| Subgroup | Region | Points | MAE | RMSE | Bias | Scaled MAE | Ratio to comparator |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DJF | GRID-EAST | 3,984 | 0.0321 | 0.0678 | +0.0000 | 0.153 | 0.467 |
| DJF | GRID-NORTH | 3,984 | 0.0218 | 0.0472 | -0.0034 | 0.149 | 0.496 |
| DJF | GRID-SOUTH | 3,984 | 0.0194 | 0.0395 | +0.0042 | 0.147 | 0.424 |
| JJA | GRID-EAST | 4,416 | 0.1285 | 0.2168 | -0.0226 | 0.611 | 0.472 |
| JJA | GRID-NORTH | 4,416 | 0.0890 | 0.1559 | -0.0011 | 0.606 | 0.453 |
| JJA | GRID-SOUTH | 4,416 | 0.0741 | 0.1255 | +0.0093 | 0.560 | 0.419 |
| MAM | GRID-EAST | 4,416 | 0.0853 | 0.1625 | +0.0032 | 0.406 | 0.328 |
| MAM | GRID-NORTH | 4,416 | 0.0711 | 0.1229 | +0.0148 | 0.484 | 0.342 |
| MAM | GRID-SOUTH | 4,416 | 0.0558 | 0.1048 | -0.0038 | 0.422 | 0.307 |
| SON | GRID-EAST | 4,368 | 0.0525 | 0.1140 | +0.0010 | 0.250 | 0.366 |
| SON | GRID-NORTH | 4,368 | 0.0296 | 0.0604 | +0.0010 | 0.201 | 0.341 |
| SON | GRID-SOUTH | 4,368 | 0.0311 | 0.0608 | +0.0046 | 0.235 | 0.368 |
| daylight | GRID-EAST | 9,008 | 0.1388 | 0.2103 | -0.0146 | 0.660 | 0.385 |
| daylight | GRID-NORTH | 9,024 | 0.0967 | 0.1481 | +0.0001 | 0.658 | 0.373 |
| daylight | GRID-SOUTH | 9,010 | 0.0839 | 0.1247 | +0.0033 | 0.634 | 0.354 |
| night | GRID-EAST | 8,176 | 0.0062 | 0.0101 | +0.0062 | 0.030 | n/m |
| night | GRID-NORTH | 8,160 | 0.0062 | 0.0101 | +0.0062 | 0.042 | n/m |
| night | GRID-SOUTH | 8,174 | 0.0038 | 0.0060 | +0.0038 | 0.029 | n/m |
| rest_day | GRID-EAST | 4,944 | 0.0775 | 0.1536 | -0.0172 | 0.369 | 0.400 |
| rest_day | GRID-NORTH | 4,944 | 0.0499 | 0.0998 | +0.0106 | 0.340 | 0.329 |
| rest_day | GRID-SOUTH | 4,944 | 0.0465 | 0.0924 | -0.0016 | 0.351 | 0.347 |
| window_with_clock_change | GRID-EAST | 96 | 0.0724 | 0.1354 | +0.0457 | 0.345 | 0.564 |
| window_with_clock_change | GRID-NORTH | 96 | 0.0477 | 0.0899 | -0.0352 | 0.325 | 0.636 |
| window_with_clock_change | GRID-SOUTH | 96 | 0.0312 | 0.0545 | +0.0007 | 0.235 | 0.818 |
| working_day | GRID-EAST | 12,240 | 0.0750 | 0.1520 | +0.0003 | 0.357 | 0.400 |
| working_day | GRID-NORTH | 12,240 | 0.0553 | 0.1105 | -0.0001 | 0.376 | 0.426 |
| working_day | GRID-SOUTH | 12,240 | 0.0455 | 0.0896 | +0.0057 | 0.344 | 0.378 |

### solar/week_ahead

| Subgroup | Region | Points | MAE | RMSE | Bias | Scaled MAE | Ratio to comparator |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DJF | GRID-EAST | 27,888 | 0.0379 | 0.0835 | -0.0054 | 0.180 | 0.571 |
| DJF | GRID-NORTH | 27,888 | 0.0254 | 0.0559 | -0.0032 | 0.173 | 0.605 |
| DJF | GRID-SOUTH | 27,888 | 0.0247 | 0.0548 | -0.0012 | 0.187 | 0.556 |
| JJA | GRID-EAST | 30,912 | 0.1643 | 0.2963 | -0.0461 | 0.782 | 0.608 |
| JJA | GRID-NORTH | 30,912 | 0.1148 | 0.2010 | -0.0184 | 0.781 | 0.614 |
| JJA | GRID-SOUTH | 30,912 | 0.1037 | 0.1858 | -0.0170 | 0.783 | 0.568 |
| MAM | GRID-EAST | 30,912 | 0.1213 | 0.2367 | -0.0109 | 0.577 | 0.430 |
| MAM | GRID-NORTH | 30,912 | 0.0923 | 0.1729 | +0.0009 | 0.628 | 0.432 |
| MAM | GRID-SOUTH | 30,912 | 0.0801 | 0.1555 | -0.0066 | 0.605 | 0.464 |
| SON | GRID-EAST | 30,576 | 0.0636 | 0.1373 | +0.0050 | 0.303 | 0.427 |
| SON | GRID-NORTH | 30,576 | 0.0436 | 0.0953 | -0.0009 | 0.296 | 0.432 |
| SON | GRID-SOUTH | 30,576 | 0.0420 | 0.0859 | +0.0033 | 0.317 | 0.455 |
| daylight | GRID-EAST | 63,056 | 0.1830 | 0.2875 | -0.0326 | 0.871 | 0.491 |
| daylight | GRID-NORTH | 63,168 | 0.1294 | 0.2003 | -0.0147 | 0.881 | 0.491 |
| daylight | GRID-SOUTH | 63,069 | 0.1180 | 0.1835 | -0.0138 | 0.891 | 0.495 |
| night | GRID-EAST | 57,232 | 0.0051 | 0.0081 | +0.0051 | 0.024 | n/m |
| night | GRID-NORTH | 57,120 | 0.0047 | 0.0073 | +0.0047 | 0.032 | n/m |
| night | GRID-SOUTH | 57,219 | 0.0037 | 0.0058 | +0.0037 | 0.028 | n/m |
| rest_day | GRID-EAST | 34,944 | 0.0982 | 0.2114 | -0.0203 | 0.467 | 0.510 |
| rest_day | GRID-NORTH | 34,944 | 0.0693 | 0.1467 | -0.0024 | 0.472 | 0.488 |
| rest_day | GRID-SOUTH | 34,944 | 0.0624 | 0.1280 | -0.0094 | 0.471 | 0.496 |
| window_with_clock_change | GRID-EAST | 4,704 | 0.0743 | 0.1538 | -0.0052 | 0.354 | 0.391 |
| window_with_clock_change | GRID-NORTH | 4,704 | 0.0512 | 0.1063 | -0.0007 | 0.348 | 0.428 |
| window_with_clock_change | GRID-SOUTH | 4,704 | 0.0523 | 0.1033 | -0.0020 | 0.395 | 0.438 |
| working_day | GRID-EAST | 85,344 | 0.0984 | 0.2069 | -0.0123 | 0.468 | 0.501 |
| working_day | GRID-NORTH | 85,344 | 0.0705 | 0.1447 | -0.0068 | 0.480 | 0.516 |
| working_day | GRID-SOUTH | 85,344 | 0.0641 | 0.1349 | -0.0039 | 0.484 | 0.514 |

### wind/day_ahead

| Subgroup | Region | Points | MAE | RMSE | Bias | Scaled MAE | Ratio to comparator |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DJF | GRID-EAST | 3,984 | 0.2458 | 0.3240 | +0.0112 | 0.394 | 0.398 |
| DJF | GRID-NORTH | 3,984 | 0.2136 | 0.2888 | +0.0363 | 0.385 | 0.410 |
| DJF | GRID-SOUTH | 3,984 | 0.3559 | 0.4830 | +0.0463 | 0.437 | 0.391 |
| JJA | GRID-EAST | 4,416 | 0.1582 | 0.2514 | -0.0010 | 0.254 | 0.391 |
| JJA | GRID-NORTH | 4,416 | 0.1244 | 0.1945 | +0.0055 | 0.225 | 0.312 |
| JJA | GRID-SOUTH | 4,416 | 0.1957 | 0.2978 | -0.0007 | 0.240 | 0.344 |
| MAM | GRID-EAST | 4,416 | 0.2092 | 0.2841 | -0.0081 | 0.336 | 0.309 |
| MAM | GRID-NORTH | 4,416 | 0.1953 | 0.2927 | -0.0431 | 0.352 | 0.335 |
| MAM | GRID-SOUTH | 4,416 | 0.2866 | 0.4176 | -0.0600 | 0.352 | 0.315 |
| SON | GRID-EAST | 4,368 | 0.2169 | 0.3096 | -0.0525 | 0.348 | 0.314 |
| SON | GRID-NORTH | 4,368 | 0.1558 | 0.2421 | -0.0032 | 0.281 | 0.289 |
| SON | GRID-SOUTH | 4,368 | 0.2615 | 0.3985 | -0.0431 | 0.321 | 0.289 |
| rest_day | GRID-EAST | 4,944 | 0.1912 | 0.2690 | -0.0098 | 0.307 | 0.315 |
| rest_day | GRID-NORTH | 4,944 | 0.1770 | 0.2650 | +0.0055 | 0.319 | 0.362 |
| rest_day | GRID-SOUTH | 4,944 | 0.2684 | 0.3986 | -0.0435 | 0.329 | 0.310 |
| window_with_clock_change | GRID-EAST | 96 | 0.3530 | 0.4251 | -0.1931 | 0.566 | 0.221 |
| window_with_clock_change | GRID-NORTH | 96 | 0.1801 | 0.2632 | -0.1540 | 0.325 | 0.117 |
| window_with_clock_change | GRID-SOUTH | 96 | 0.3126 | 0.3557 | +0.0610 | 0.384 | 0.219 |
| working_day | GRID-EAST | 12,240 | 0.2127 | 0.3018 | -0.0144 | 0.341 | 0.359 |
| working_day | GRID-NORTH | 12,240 | 0.1690 | 0.2535 | -0.0051 | 0.305 | 0.326 |
| working_day | GRID-SOUTH | 12,240 | 0.2747 | 0.4042 | -0.0047 | 0.337 | 0.342 |

### wind/week_ahead

| Subgroup | Region | Points | MAE | RMSE | Bias | Scaled MAE | Ratio to comparator |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DJF | GRID-EAST | 27,888 | 0.3710 | 0.4661 | +0.0128 | 0.595 | 0.489 |
| DJF | GRID-NORTH | 27,888 | 0.3196 | 0.4262 | +0.0166 | 0.577 | 0.489 |
| DJF | GRID-SOUTH | 27,888 | 0.5113 | 0.6615 | -0.0164 | 0.628 | 0.460 |
| JJA | GRID-EAST | 30,912 | 0.2106 | 0.3034 | +0.0165 | 0.338 | 0.456 |
| JJA | GRID-NORTH | 30,912 | 0.1820 | 0.2848 | +0.0021 | 0.328 | 0.418 |
| JJA | GRID-SOUTH | 30,912 | 0.2862 | 0.4212 | +0.0248 | 0.351 | 0.447 |
| MAM | GRID-EAST | 30,912 | 0.3010 | 0.4096 | -0.0310 | 0.483 | 0.428 |
| MAM | GRID-NORTH | 30,912 | 0.2747 | 0.3887 | -0.0333 | 0.496 | 0.431 |
| MAM | GRID-SOUTH | 30,912 | 0.4228 | 0.5956 | -0.0688 | 0.519 | 0.414 |
| SON | GRID-EAST | 30,576 | 0.3010 | 0.4178 | -0.0682 | 0.483 | 0.438 |
| SON | GRID-NORTH | 30,576 | 0.2347 | 0.3466 | -0.0120 | 0.424 | 0.418 |
| SON | GRID-SOUTH | 30,576 | 0.3606 | 0.5457 | -0.1057 | 0.443 | 0.387 |
| rest_day | GRID-EAST | 34,944 | 0.2804 | 0.3801 | -0.0083 | 0.450 | 0.454 |
| rest_day | GRID-NORTH | 34,944 | 0.2524 | 0.3674 | -0.0029 | 0.456 | 0.446 |
| rest_day | GRID-SOUTH | 34,944 | 0.3785 | 0.5368 | -0.0453 | 0.465 | 0.417 |
| window_with_clock_change | GRID-EAST | 4,704 | 0.4157 | 0.5480 | -0.1956 | 0.667 | 0.459 |
| window_with_clock_change | GRID-NORTH | 4,704 | 0.3271 | 0.4627 | -0.1151 | 0.590 | 0.396 |
| window_with_clock_change | GRID-SOUTH | 4,704 | 0.5668 | 0.7929 | -0.2521 | 0.696 | 0.451 |
| working_day | GRID-EAST | 85,344 | 0.2995 | 0.4104 | -0.0222 | 0.481 | 0.452 |
| working_day | GRID-NORTH | 85,344 | 0.2506 | 0.3623 | -0.0090 | 0.452 | 0.438 |
| working_day | GRID-SOUTH | 85,344 | 0.3981 | 0.5696 | -0.0406 | 0.489 | 0.430 |

## Lead time

Three-region means. Day-ahead is by half-hour; week-ahead is by lead day. `—` means the comparator error was zero in at least one region.

### demand/day_ahead

| Lead half-hour | Scaled MAE | Ratio to comparator |
| --- | --- | --- |
| 1 | 0.347 | 0.614 |
| 2 | 0.348 | 0.645 |
| 3 | 0.372 | 0.687 |
| 4 | 0.372 | 0.681 |
| 5 | 0.376 | 0.670 |
| 6 | 0.374 | 0.658 |
| 7 | 0.375 | 0.647 |
| 8 | 0.374 | 0.629 |
| 9 | 0.381 | 0.614 |
| 10 | 0.394 | 0.575 |
| 11 | 0.419 | 0.547 |
| 12 | 0.453 | 0.520 |
| 13 | 0.510 | 0.519 |
| 14 | 0.567 | 0.533 |
| 15 | 0.609 | 0.549 |
| 16 | 0.624 | 0.539 |
| 17 | 0.614 | 0.516 |
| 18 | 0.585 | 0.493 |
| 19 | 0.566 | 0.487 |
| 20 | 0.557 | 0.496 |
| 21 | 0.557 | 0.503 |
| 22 | 0.558 | 0.504 |
| 23 | 0.558 | 0.509 |
| 24 | 0.565 | 0.508 |
| 25 | 0.561 | 0.502 |
| 26 | 0.559 | 0.507 |
| 27 | 0.567 | 0.513 |
| 28 | 0.594 | 0.527 |
| 29 | 0.617 | 0.531 |
| 30 | 0.640 | 0.536 |
| 31 | 0.674 | 0.539 |
| 32 | 0.708 | 0.544 |
| 33 | 0.732 | 0.546 |
| 34 | 0.750 | 0.543 |
| 35 | 0.752 | 0.539 |
| 36 | 0.738 | 0.523 |
| 37 | 0.719 | 0.511 |
| 38 | 0.692 | 0.501 |
| 39 | 0.659 | 0.501 |
| 40 | 0.607 | 0.490 |
| 41 | 0.559 | 0.491 |
| 42 | 0.532 | 0.520 |
| 43 | 0.514 | 0.563 |
| 44 | 0.509 | 0.631 |
| 45 | 0.514 | 0.719 |
| 46 | 0.524 | 0.795 |
| 47 | 0.494 | 0.803 |
| 48 | 0.504 | 0.865 |

### demand/week_ahead

| Lead day | Scaled MAE | Ratio to comparator |
| --- | --- | --- |
| 1 | 0.557 | 0.563 |
| 2 | 0.575 | 0.578 |
| 3 | 0.582 | 0.585 |
| 4 | 0.596 | 0.598 |
| 5 | 0.614 | 0.617 |
| 6 | 0.641 | 0.571 |
| 7 | 0.652 | 0.574 |

### solar/day_ahead

| Lead half-hour | Scaled MAE | Ratio to comparator |
| --- | --- | --- |
| 1 | 0.026 | — |
| 2 | 0.026 | — |
| 3 | 0.024 | — |
| 4 | 0.024 | — |
| 5 | 0.024 | — |
| 6 | 0.024 | — |
| 7 | 0.024 | — |
| 8 | 0.024 | — |
| 9 | 0.033 | 1.320 |
| 10 | 0.062 | 0.882 |
| 11 | 0.115 | 0.712 |
| 12 | 0.174 | 0.592 |
| 13 | 0.219 | 0.469 |
| 14 | 0.291 | 0.435 |
| 15 | 0.396 | 0.461 |
| 16 | 0.472 | 0.425 |
| 17 | 0.542 | 0.394 |
| 18 | 0.617 | 0.372 |
| 19 | 0.705 | 0.362 |
| 20 | 0.786 | 0.352 |
| 21 | 0.865 | 0.350 |
| 22 | 0.922 | 0.345 |
| 23 | 0.968 | 0.355 |
| 24 | 0.995 | 0.356 |
| 25 | 0.991 | 0.358 |
| 26 | 0.976 | 0.358 |
| 27 | 0.931 | 0.358 |
| 28 | 0.886 | 0.359 |
| 29 | 0.826 | 0.358 |
| 30 | 0.756 | 0.363 |
| 31 | 0.665 | 0.357 |
| 32 | 0.572 | 0.371 |
| 33 | 0.486 | 0.380 |
| 34 | 0.414 | 0.423 |
| 35 | 0.339 | 0.448 |
| 36 | 0.264 | 0.486 |
| 37 | 0.202 | 0.572 |
| 38 | 0.150 | 0.715 |
| 39 | 0.097 | 0.934 |
| 40 | 0.056 | 1.460 |
| 41 | 0.031 | — |
| 42 | 0.025 | — |
| 43 | 0.023 | — |
| 44 | 0.022 | — |
| 45 | 0.022 | — |
| 46 | 0.022 | — |
| 47 | 0.020 | — |
| 48 | 0.020 | — |

### solar/week_ahead

| Lead day | Scaled MAE | Ratio to comparator |
| --- | --- | --- |
| 1 | 0.367 | 0.399 |
| 2 | 0.423 | 0.463 |
| 3 | 0.443 | 0.461 |
| 4 | 0.474 | 0.496 |
| 5 | 0.509 | 0.549 |
| 6 | 0.551 | 0.594 |
| 7 | 0.560 | 0.584 |

### wind/day_ahead

| Lead half-hour | Scaled MAE | Ratio to comparator |
| --- | --- | --- |
| 1 | 0.294 | 0.324 |
| 2 | 0.297 | 0.328 |
| 3 | 0.299 | 0.329 |
| 4 | 0.301 | 0.325 |
| 5 | 0.300 | 0.325 |
| 6 | 0.302 | 0.329 |
| 7 | 0.297 | 0.323 |
| 8 | 0.300 | 0.326 |
| 9 | 0.302 | 0.322 |
| 10 | 0.306 | 0.327 |
| 11 | 0.305 | 0.323 |
| 12 | 0.307 | 0.322 |
| 13 | 0.309 | 0.321 |
| 14 | 0.311 | 0.320 |
| 15 | 0.306 | 0.319 |
| 16 | 0.308 | 0.320 |
| 17 | 0.319 | 0.329 |
| 18 | 0.321 | 0.331 |
| 19 | 0.328 | 0.336 |
| 20 | 0.334 | 0.345 |
| 21 | 0.340 | 0.350 |
| 22 | 0.339 | 0.349 |
| 23 | 0.338 | 0.348 |
| 24 | 0.337 | 0.348 |
| 25 | 0.336 | 0.347 |
| 26 | 0.333 | 0.342 |
| 27 | 0.327 | 0.335 |
| 28 | 0.331 | 0.340 |
| 29 | 0.328 | 0.335 |
| 30 | 0.334 | 0.340 |
| 31 | 0.339 | 0.344 |
| 32 | 0.335 | 0.343 |
| 33 | 0.332 | 0.344 |
| 34 | 0.343 | 0.352 |
| 35 | 0.344 | 0.350 |
| 36 | 0.341 | 0.351 |
| 37 | 0.339 | 0.346 |
| 38 | 0.337 | 0.341 |
| 39 | 0.338 | 0.343 |
| 40 | 0.338 | 0.342 |
| 41 | 0.335 | 0.341 |
| 42 | 0.332 | 0.339 |
| 43 | 0.340 | 0.349 |
| 44 | 0.341 | 0.350 |
| 45 | 0.344 | 0.357 |
| 46 | 0.340 | 0.354 |
| 47 | 0.350 | 0.361 |
| 48 | 0.348 | 0.359 |

### wind/week_ahead

| Lead day | Scaled MAE | Ratio to comparator |
| --- | --- | --- |
| 1 | 0.349 | 0.363 |
| 2 | 0.390 | 0.387 |
| 3 | 0.425 | 0.410 |
| 4 | 0.470 | 0.428 |
| 5 | 0.520 | 0.455 |
| 6 | 0.544 | 0.487 |
| 7 | 0.583 | 0.531 |
