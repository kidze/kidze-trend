# kidze-trend v1 -- regime-gated momentum + trend-following

4yr (2022-07->2026-07). Gate = regime filter (bull=BTC>SMA200; trend=BTC efficiency-ratio>thr).

- benchmark EW-12 basket: full-4yr +20%; OOS-2yr -42%

## Does the REGIME GATE fix the OOS failure? (held-out OOS-2yr total, by gate)
```
MOM-TS  : none=-21%(med) bull=+6%(med) trend=-39%(med) 
MOM-XS  : none=-35%(med) bull=+33%(med) trend=-28%(med) 
TREND   : none=-30%(med) bull=-24%(med) trend=-31%(med) 
```
  (if trend/bull >> none, the regime gate works — the owner's hypothesis)

## OOS-selection: rank on first-2yr, measure HELD-OUT last-2yr (per strat x gate)
```
MOM-TS   gate=none : top-by-first2 -> held-out median -20.6%, %pos 0% (n=8)
MOM-TS   gate=bull : top-by-first2 -> held-out median +6.0%, %pos 50% (n=8)
MOM-TS   gate=trend: top-by-first2 -> held-out median -39.4%, %pos 25% (n=8)
MOM-XS   gate=none : top-by-first2 -> held-out median -29.7%, %pos 0% (n=8)
MOM-XS   gate=bull : top-by-first2 -> held-out median +51.5%, %pos 100% (n=8)
MOM-XS   gate=trend: top-by-first2 -> held-out median -33.2%, %pos 0% (n=8)
TREND    gate=none : top-by-first2 -> held-out median -33.7%, %pos 0% (n=4)
TREND    gate=bull : top-by-first2 -> held-out median -40.5%, %pos 0% (n=4)
TREND    gate=trend: top-by-first2 -> held-out median -72.3%, %pos 0% (n=4)
```

## Best cells overall (by held-out OOS-2yr)
```
 strat lb          ens  er_thr  gate  full4_total  first2_total  oos2_total  oos2_sharpe  oos2_psr
MOM-TS 60                  0.3  none        0.122        -0.391       0.844        0.944     0.926
MOM-TS 60                  0.4  none        0.122        -0.391       0.844        0.944     0.926
MOM-XS 60                  0.4  bull        1.911         0.722       0.690        1.174     0.953
MOM-XS 60                  0.3  bull        1.911         0.722       0.690        1.174     0.953
MOM-TS 60                  0.3  bull        0.265        -0.128       0.451        0.679     0.843
MOM-TS 60                  0.4  bull        0.265        -0.128       0.451        0.679     0.843
MOM-TS 30                  0.4  bull        1.914         1.147       0.357        0.572     0.803
MOM-TS 30                  0.3  bull        1.914         1.147       0.357        0.572     0.803
 TREND    [10, 20, 40]     0.3 trend        0.533         0.142       0.343        0.533     0.783
MOM-XS 30                  0.3  bull        0.465         0.093       0.340        0.553     0.797
```