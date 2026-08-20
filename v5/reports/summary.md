# kidze-trend v5 — fresh-data revalidation (2021-09-15 -> 2026-08-20, held-out from 2024-08-20)

data refreshed through 2026-08-20 (scripts/update_data.py, full re-download, 12 majors)

## TOP20 live ensemble (deployed book; mean of per-cell NET returns — cost-conservative)
```
TOP20 continuous           total  +149.3%  CAGR  +20.4%  Sortino  1.98  Sharpe  1.21  maxDD -23.4%  Calmar  0.87  PSR 0.997  exp 70%
TOP20 held-out(2y)         total   +59.6%  CAGR  +26.3%  Sortino  2.84  Sharpe  1.63  maxDD -10.0%  Calmar  2.63  PSR 0.985  exp 71%

turnover/day: netted book 14.5% of equity vs per-cell avg 16.7% (netting advantage — sim charges the HIGHER one)
per-year: 2021:+10%  2022:+2%  2023:+23%  2024:+55%  2025:+13%  2026:+4%

freeze-period check 2026-07-19 -> 2026-08-20: total -0.57% (30/33 days with positions)
```

## Grid health (315 cells, v3 methodology, fresh data)
```
cells 315 | Sharpe>0 98% | Sharpe>1 9% | G1 (maxDD<=35%) 84% | median Calmar 0.39
(v3 on 2026-07 data was: 100% / 47% / 84% / median Calmar ~1.0-1.4 family)
```

## Reference cells on fresh data (v3/v4 recommendations — NOT re-picking)
```
cell (60, 3, 200)          total  +169.0%  CAGR  +22.2%  Sortino  1.71  Sharpe  1.11  maxDD -21.1%  Calmar  1.05  PSR 0.993  exp 54%
cell (90, 3, 120)          total  +144.6%  CAGR  +19.9%  Sortino  1.54  Sharpe  1.02  maxDD -29.4%  Calmar  0.68  PSR 0.980  exp 53%
cell (21, 6, 120)          total  +115.9%  CAGR  +16.9%  Sortino  2.07  Sharpe  1.28  maxDD -18.5%  Calmar  0.92  PSR 0.997  exp 53%
cell (14, 2, 100)          total  +223.3%  CAGR  +26.9%  Sortino  1.90  Sharpe  1.12  maxDD -29.2%  Calmar  0.92  PSR 0.996  exp 52%
```

## Acceptance (SPEC v5)
```
PASS  A1 ens positive full+oos
PASS  A1 ens oos Sharpe >= 0.7
PASS  A1 ens maxDD >= -25% (full)
PASS  A2 grid Sharpe>0 >= 95%
PASS  A3 freeze segment ~flat (|ret|<2%)
```

**VERDICT: PASS — cleared for shadow deploy**