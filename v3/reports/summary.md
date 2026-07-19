# kidze-trend v3 — results (2021-08-14 -> 2026-07-19, held-out from 2024-07-19)

grid: 315 cells | Sharpe>0: 100% | Sharpe>1: 35% | G1 (maxDD<=35%): 84% | median Calmar 0.64

## WF deployment modes (from START+2y, Calmar-ranked, DD-gated, 1d embargo)
```
WF-best  : CAGR +25.8%, Sharpe 1.44, maxDD -19%, Calmar 1.39
WF-ens10 : CAGR +23.0%, Sharpe 1.29, maxDD -20%, Calmar 1.14
```

## Rank persistence (rank on trailing 2y -> next 6mo Sharpe, top vs bottom decile)
```
2023-08-14: top +2.48  bottom +2.87
2024-02-12: top +0.56  bottom +0.81
2024-08-12: top +1.99  bottom +2.97
2025-02-10: top -0.34  bottom -0.90
2025-08-11: top +1.34  bottom +0.02
AVG : top +1.21  bottom +1.15
```

## WARRIORS (G1 maxDD<=35%, ranked by compound; Calmar & DD shown; lag1 = 1-day exec-lag stress)
```
 L  n  sma  total  cagr  sharpe  maxdd  calmar   psr  oos_total  oos_sharpe  oos_maxdd  lag1_total
14  2  100  2.947 0.321   1.203 -0.294   1.094 0.999      1.106       1.693     -0.187       1.647
14  2   75  2.807 0.312   1.141 -0.318   0.980 0.998      0.989       1.575     -0.167       0.874
14  2   50  2.782 0.310   1.154 -0.317   0.978 0.998      0.822       1.408     -0.193       0.658
14  2  120  2.614 0.298   1.125 -0.309   0.963 0.998      1.121       1.678     -0.147       1.384
60  3  200  2.606 0.297   1.300 -0.216   1.377 0.999      0.561       1.360     -0.105       1.959
90  2  200  2.576 0.295   1.153 -0.320   0.921 0.994      0.740       1.452     -0.154       1.692
90  3  120  2.475 0.288   1.267 -0.291   0.988 0.997      0.537       1.404     -0.137       2.277
90  3   75  2.451 0.286   1.256 -0.350   0.818 0.997      0.517       1.401     -0.161       1.582
```

## Most-picked by WF-best
```
  (42, 4, 50): 10 months
  (21, 6, 120): 10 months
  (21, 5, 120): 3 months
  (28, 6, 150): 2 months
  (60, 4, 120): 1 months
  (60, 4, 175): 1 months
```

## Top warrior (14, 2, 100) per-year
```
2021:+43%  2022:+2%  2023:+28%  2024:+73%  2025:+4%  2026:+18%
```