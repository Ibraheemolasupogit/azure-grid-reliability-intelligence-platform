# E03C-B1 development-fold threshold results

Generated from stored E03B out-of-fold forecasts (no model fitted). All data is synthetic.
**These are safeguard results, not accuracy results, and no 2025 value is involved.**
Context and limits: [E03C-B1 record](../../../milestones/enterprise/e03c-b1-frozen-fit.md).
The frozen rule takes the 5% zero share over all supplied origins; applying it fold by fold,
as here, is a finer diagnostic. Productive thresholds use each fold's training origins only.
"Judged" and "worst block" refer to 48-step blocks with at least 6 productive half-hours.
Week-ahead windows overlap, so their counts are forecast points, not distinct half-hours.

## Renewable zeros, all 12 out-of-fold months pooled

| Task | Region | Productive | Productive zeros | Pooled share | Worst fold share (fold) | Judged blocks | All-zero judged | Worst block share | Night points | Night zeros | Low-light zeros | Other non-productive zeros | Stale-fit share |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| solar/day_ahead | GRID-EAST | 5121 | 0 | 0.000% | 0.000% (2024-01) | 276 | 0 | 0.0% | 8562 | 4000 | 1 | — | 0.000% |
| solar/day_ahead | GRID-NORTH | 4979 | 0 | 0.000% | 0.000% (2024-01) | 268 | 0 | 0.0% | 8560 | 4407 | 15 | — | 0.000% |
| solar/day_ahead | GRID-SOUTH | 5120 | 0 | 0.000% | 0.000% (2024-01) | 282 | 0 | 0.0% | 8570 | 4494 | 8 | — | 0.000% |
| solar/week_ahead | GRID-EAST | 35303 | 0 | 0.000% | 0.000% (2024-01) | 1948 | 0 | 0.0% | 59944 | 26768 | 30 | — | 0.000% |
| solar/week_ahead | GRID-NORTH | 34038 | 0 | 0.000% | 0.000% (2024-01) | 1843 | 0 | 0.0% | 59921 | 31915 | 49 | — | 0.000% |
| solar/week_ahead | GRID-SOUTH | 35548 | 0 | 0.000% | 0.000% (2024-01) | 2014 | 0 | 0.0% | 59990 | 28631 | 41 | — | 0.000% |
| wind/day_ahead | GRID-EAST | 13457 | 0 | 0.000% | 0.000% (2024-01) | 325 | 0 | 0.0% | — | — | — | 1123 | 0.000% |
| wind/day_ahead | GRID-NORTH | 13176 | 0 | 0.000% | 0.000% (2024-01) | 324 | 0 | 0.0% | — | — | — | 1652 | 0.000% |
| wind/day_ahead | GRID-SOUTH | 13402 | 0 | 0.000% | 0.000% (2024-01) | 327 | 0 | 0.0% | — | — | — | 1182 | 0.000% |
| wind/week_ahead | GRID-EAST | 89685 | 0 | 0.000% | 0.000% (2024-01) | 2267 | 0 | 0.0% | — | — | — | 4716 | 0.000% |
| wind/week_ahead | GRID-NORTH | 88285 | 0 | 0.000% | 0.000% (2024-01) | 2237 | 0 | 0.0% | — | — | — | 7012 | 0.000% |
| wind/week_ahead | GRID-SOUTH | 88519 | 0 | 0.000% | 0.000% (2024-01) | 2256 | 0 | 0.0% | — | — | — | 5109 | 0.000% |

## Every target, horizon, region and fold

Cells are `productive zeros / productive points`; solar adds `n` = night zeros / night points. PASS or FAIL is the verdict of every frozen prediction rule for the task and fold.

### demand/day_ahead

| Fold | Origins | Verdict | GRID-EAST raw min–max (× normaliser); min block range MW | GRID-NORTH raw min–max (× normaliser); min block range MW | GRID-SOUTH raw min–max (× normaliser); min block range MW |
| --- | --- | --- | --- | --- | --- |
| 2024-01 | 31 | PASS | 0.596–1.790; 5.010 | 0.611–1.755; 4.462 | 0.582–1.756; 3.966 |
| 2024-02 | 29 | PASS | 0.564–1.751; 4.695 | 0.572–1.734; 4.219 | 0.555–1.690; 3.880 |
| 2024-03 | 31 | PASS | 0.514–1.588; 4.464 | 0.521–1.571; 3.995 | 0.523–1.568; 3.691 |
| 2024-04 | 30 | PASS | 0.499–1.498; 4.434 | 0.503–1.493; 3.877 | 0.478–1.487; 3.544 |
| 2024-05 | 31 | PASS | 0.461–1.443; 4.241 | 0.450–1.447; 3.734 | 0.472–1.457; 3.410 |
| 2024-06 | 30 | PASS | 0.465–1.412; 4.114 | 0.463–1.400; 3.477 | 0.478–1.402; 3.391 |
| 2024-07 | 31 | PASS | 0.478–1.415; 4.094 | 0.448–1.408; 3.568 | 0.485–1.395; 3.340 |
| 2024-08 | 31 | PASS | 0.482–1.393; 4.063 | 0.448–1.381; 3.435 | 0.487–1.393; 3.278 |
| 2024-09 | 30 | PASS | 0.476–1.509; 4.103 | 0.477–1.487; 3.557 | 0.492–1.483; 3.355 |
| 2024-10 | 31 | PASS | 0.507–1.570; 4.293 | 0.530–1.554; 3.750 | 0.518–1.549; 3.545 |
| 2024-11 | 30 | PASS | 0.530–1.729; 4.338 | 0.532–1.679; 3.833 | 0.521–1.673; 3.546 |
| 2024-12 | 24 | PASS | 0.552–1.686; 4.758 | 0.578–1.689; 4.242 | 0.584–1.669; 3.803 |
| stale 2023 fit on 2024 | 359 | PASS | 0.468–1.790; 4.103 | 0.456–1.755; 3.464 | 0.477–1.756; 3.300 |

### demand/week_ahead

| Fold | Origins | Verdict | GRID-EAST raw min–max (× normaliser); min block range MW | GRID-NORTH raw min–max (× normaliser); min block range MW | GRID-SOUTH raw min–max (× normaliser); min block range MW |
| --- | --- | --- | --- | --- | --- |
| 2024-01 | 31 | PASS | 0.599–1.779; 4.463 | 0.597–1.760; 3.952 | 0.598–1.722; 3.601 |
| 2024-02 | 29 | PASS | 0.553–1.739; 4.582 | 0.562–1.748; 4.144 | 0.511–1.731; 3.789 |
| 2024-03 | 31 | PASS | 0.476–1.592; 4.386 | 0.499–1.592; 3.892 | 0.511–1.575; 3.643 |
| 2024-04 | 30 | PASS | 0.446–1.524; 4.340 | 0.450–1.518; 3.701 | 0.467–1.496; 3.514 |
| 2024-05 | 31 | PASS | 0.446–1.482; 4.144 | 0.428–1.461; 3.746 | 0.459–1.505; 3.421 |
| 2024-06 | 30 | PASS | 0.449–1.435; 4.089 | 0.443–1.430; 3.543 | 0.459–1.414; 3.382 |
| 2024-07 | 31 | PASS | 0.458–1.449; 4.145 | 0.433–1.408; 3.433 | 0.464–1.423; 3.360 |
| 2024-08 | 31 | PASS | 0.460–1.430; 4.102 | 0.439–1.408; 3.450 | 0.470–1.421; 3.307 |
| 2024-09 | 30 | PASS | 0.463–1.539; 4.069 | 0.453–1.492; 3.472 | 0.485–1.491; 3.364 |
| 2024-10 | 31 | PASS | 0.502–1.580; 4.224 | 0.518–1.593; 3.697 | 0.504–1.550; 3.446 |
| 2024-11 | 30 | PASS | 0.549–1.721; 4.342 | 0.533–1.683; 3.720 | 0.528–1.680; 3.381 |
| 2024-12 | 24 | PASS | 0.557–1.711; 4.666 | 0.569–1.687; 4.077 | 0.580–1.655; 3.751 |
| stale 2023 fit on 2024 | 359 | PASS | 0.456–1.779; 4.069 | 0.440–1.760; 3.444 | 0.467–1.727; 3.332 |

### solar/day_ahead

| Fold | Origins | Verdict | GRID-EAST | GRID-NORTH | GRID-SOUTH |
| --- | --- | --- | --- | --- | --- |
| 2024-01 | 31 | PASS | 0/71; n 207/984 | 0/44; n 658/1013 | 0/100; n 485/974 |
| 2024-02 | 29 | PASS | 0/286; n 558/832 | 0/265; n 626/845 | 0/285; n 538/825 |
| 2024-03 | 31 | PASS | 0/474; n 546/762 | 0/472; n 178/767 | 0/492; n 638/760 |
| 2024-04 | 30 | PASS | 0/590; n 458/611 | 0/565; n 98/601 | 0/566; n 593/620 |
| 2024-05 | 31 | PASS | 0/711; n 175/521 | 0/729; n 0/497 | 0/705; n 530/530 |
| 2024-06 | 30 | PASS | 0/707; n 0/446 | 0/702; n 187/422 | 0/671; n 210/480 |
| 2024-07 | 31 | PASS | 0/714; n 148/503 | 0/728; n 441/473 | 0/698; n 184/514 |
| 2024-08 | 31 | PASS | 0/652; n 176/601 | 0/656; n 578/588 | 0/667; n 6/610 |
| 2024-09 | 30 | PASS | 0/445; n 525/708 | 0/447; n 594/705 | 0/435; n 0/706 |
| 2024-10 | 31 | PASS | 0/300; n 63/860 | 0/272; n 546/872 | 0/288; n 113/853 |
| 2024-11 | 30 | PASS | 0/131; n 593/938 | 0/87; n 169/963 | 0/153; n 624/930 |
| 2024-12 | 24 | PASS | 0/40; n 551/796 | 0/12; n 332/814 | 0/60; n 573/768 |
| stale 2023 fit on 2024 | 359 | PASS | 0/5135; n 3674/8562 | 0/4934; n 4066/8560 | 0/5096; n 4183/8570 |

### solar/week_ahead

| Fold | Origins | Verdict | GRID-EAST | GRID-NORTH | GRID-SOUTH |
| --- | --- | --- | --- | --- | --- |
| 2024-01 | 31 | PASS | 0/745; n 2010/6835 | 0/452; n 3544/7029 | 0/824; n 3642/6776 |
| 2024-02 | 29 | PASS | 0/2102; n 3683/5740 | 0/1897; n 5335/5830 | 0/2162; n 3653/5691 |
| 2024-03 | 31 | PASS | 0/3338; n 3739/5250 | 0/3159; n 4429/5262 | 0/3420; n 2103/5236 |
| 2024-04 | 30 | PASS | 0/4124; n 3729/4193 | 0/4054; n 1105/4116 | 0/4009; n 1836/4256 |
| 2024-05 | 31 | PASS | 0/5022; n 2858/3605 | 0/5129; n 313/3416 | 0/4878; n 3036/3668 |
| 2024-06 | 30 | PASS | 0/4824; n 26/3111 | 0/4778; n 788/2943 | 0/4565; n 2525/3360 |
| 2024-07 | 31 | PASS | 0/4914; n 4/3574 | 0/4996; n 2308/3374 | 0/4791; n 1865/3640 |
| 2024-08 | 31 | PASS | 0/4342; n 87/4291 | 0/4312; n 1916/4206 | 0/4406; n 2/4354 |
| 2024-09 | 30 | PASS | 0/2934; n 738/5040 | 0/3016; n 3351/5040 | 0/2983; n 18/5026 |
| 2024-10 | 31 | PASS | 0/1944; n 2000/6104 | 0/1719; n 3394/6203 | 0/2074; n 1815/6055 |
| 2024-11 | 30 | PASS | 0/730; n 4522/6609 | 0/452; n 3109/6793 | 0/1016; n 4177/6552 |
| 2024-12 | 24 | PASS | 0/284; n 3372/5592 | 0/74; n 2323/5709 | 0/420; n 3959/5376 |
| stale 2023 fit on 2024 | 359 | PASS | 0/35356; n 25958/59944 | 0/33781; n 26950/59921 | 0/35370; n 23828/59990 |

### wind/day_ahead

| Fold | Origins | Verdict | GRID-EAST | GRID-NORTH | GRID-SOUTH |
| --- | --- | --- | --- | --- | --- |
| 2024-01 | 31 | PASS | 0/1471 | 0/1463 | 0/1480 |
| 2024-02 | 29 | PASS | 0/990 | 0/992 | 0/1007 |
| 2024-03 | 31 | PASS | 0/1219 | 0/1161 | 0/1220 |
| 2024-04 | 30 | PASS | 0/1308 | 0/1260 | 0/1267 |
| 2024-05 | 31 | PASS | 0/1238 | 0/1298 | 0/1326 |
| 2024-06 | 30 | PASS | 0/1223 | 0/1113 | 0/1066 |
| 2024-07 | 31 | PASS | 0/480 | 0/568 | 0/648 |
| 2024-08 | 31 | PASS | 0/1137 | 0/1128 | 0/1190 |
| 2024-09 | 30 | PASS | 0/944 | 0/885 | 0/835 |
| 2024-10 | 31 | PASS | 0/1101 | 0/882 | 0/1057 |
| 2024-11 | 30 | PASS | 0/1256 | 0/1335 | 0/1276 |
| 2024-12 | 24 | PASS | 0/1090 | 0/1091 | 0/1030 |
| stale 2023 fit on 2024 | 359 | PASS | 0/13605 | 0/13310 | 0/13475 |

### wind/week_ahead

| Fold | Origins | Verdict | GRID-EAST | GRID-NORTH | GRID-SOUTH |
| --- | --- | --- | --- | --- | --- |
| 2024-01 | 31 | PASS | 0/9985 | 0/10125 | 0/9870 |
| 2024-02 | 29 | PASS | 0/6335 | 0/6472 | 0/6488 |
| 2024-03 | 31 | PASS | 0/8218 | 0/8002 | 0/8105 |
| 2024-04 | 30 | PASS | 0/8672 | 0/8348 | 0/8323 |
| 2024-05 | 31 | PASS | 0/7877 | 0/8167 | 0/7928 |
| 2024-06 | 30 | PASS | 0/8059 | 0/7420 | 0/7549 |
| 2024-07 | 31 | PASS | 0/3392 | 0/4080 | 0/4012 |
| 2024-08 | 31 | PASS | 0/7641 | 0/7328 | 0/7426 |
| 2024-09 | 30 | PASS | 0/6457 | 0/6057 | 0/6012 |
| 2024-10 | 31 | PASS | 0/7421 | 0/6270 | 0/7414 |
| 2024-11 | 30 | PASS | 0/8328 | 0/8773 | 0/8562 |
| 2024-12 | 24 | PASS | 0/7300 | 0/7243 | 0/6830 |
| stale 2023 fit on 2024 | 359 | PASS | 0/90733 | 0/89103 | 0/89030 |

## Margins to the other rules (all folds)

| Task | Smallest 48-step block range, MW | Raw minimum, scale units | Raw maximum, scale units |
| --- | --- | --- | --- |
| demand/day_ahead | 3.28e+00 | 0.448 | 1.790 |
| demand/week_ahead | 3.31e+00 | 0.428 | 1.779 |
| solar/day_ahead | 1.49e-01 | -0.009 | 0.727 |
| solar/week_ahead | 1.63e-01 | -0.005 | 0.760 |
| wind/day_ahead | 4.74e-02 | -0.082 | 0.987 |
| wind/week_ahead | 3.31e-02 | -0.174 | 1.337 |

Scale units: installed capacity (solar, wind; allowed −1 to 2) or the fold's demand normaliser (demand; allowed 0 to 5).
