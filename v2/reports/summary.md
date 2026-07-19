# kidze-trend v2 — extended (1800d), expanded grid, 7 gate arms

span 2021-08-14→2026-07-19 (~4.9yr); 12 majors; funding; 20bps RT; no leverage; held-out from 2024-07-19.

## GATE-ARM HEAD-TO-HEAD (all cells per arm; the key comparison)
```
arm          nCells   %pos   medSh  bestSh  medCAGR oos_medSh
none            320    98%    0.51    1.07    +8.8%      0.08
hard            320    98%    0.84    1.41   +15.7%      0.79
soft-0.25       320   100%    0.76    1.29   +14.2%      0.51
soft-0.5        320   100%    0.69    1.23   +12.7%      0.40
soft-0.75       320   100%    0.59    1.16   +11.0%      0.27
cont            320    98%    0.77    1.30   +14.2%      0.46
cont_notrim     320    98%    0.77    1.30   +14.2%      0.46
```

## Rebalance daily vs weekly (median Sharpe, all arms)
```
daily  : median Sharpe 0.75, %positive 98%, median CAGR +14.4%
weekly : median Sharpe 0.68, %positive 100%, median CAGR +12.5%
```

## Walk-forward selected (across all 2240 cells)
```
full: CAGR +9.4%, Sharpe 0.62, maxDD -22%, PSR 0.90
held-out: CAGR +2.5%, Sharpe 0.23
```

## Grid breadth: 99% of 2240 cells Sharpe>0; 72% Sharpe>0.5; 11% Sharpe>1.0

## Top 15 cells by Sharpe (full span)
```
 L  n  sma         arm rebal  cagr  sharpe  maxdd  calmar   psr  oos_sharpe
60  4  150        hard daily 0.273   1.413 -0.220   1.242 1.000       1.544
21  5  150        hard daily 0.238   1.411 -0.200   1.190 0.999       2.221
21  5  100        hard daily 0.237   1.395 -0.207   1.146 0.999       1.995
21  4  100        hard daily 0.270   1.374 -0.199   1.356 0.999       1.905
60  3  150        hard daily 0.315   1.367 -0.216   1.458 1.000       1.769
60  4  100        hard daily 0.261   1.345 -0.220   1.187 0.999       1.338
90  3  150        hard daily 0.303   1.341 -0.272   1.112 0.998       1.786
21  4  150        hard daily 0.258   1.337 -0.199   1.293 0.999       2.065
21  5  200        hard daily 0.224   1.320 -0.200   1.120 0.999       1.852
21  5  150        cont daily 0.230   1.305 -0.200   1.151 0.999       1.602
21  5  150 cont_notrim daily 0.230   1.305 -0.200   1.151 0.999       1.602
90  2  150        hard daily 0.339   1.301 -0.324   1.045 0.998       1.879
30  5  150        hard daily 0.211   1.299 -0.209   1.008 0.998       2.033
21  5  200 cont_notrim daily 0.226   1.296 -0.200   1.132 0.999       1.629
21  5  200        cont daily 0.226   1.296 -0.200   1.132 0.999       1.629
```