# PD flags from RxClass EPC/MoA — coverage and reach, measured before building

Map config/pd_flag_map.v1.yaml (pd_flag_map.v1), applied by the ingest's own loader. **Nothing is written to the store.** Flags nsaid, ssri, thrombolytic, thrombolytic_medrt_moa are outside the contract's pd_flag vocabulary: measured here, never ingested.

Of 1,528 featurisable drugs, 1,091 have at least one EPC and 1,441 at least one MoA. Pharmacodynamic rules need no structure and no CYP/transporter data, so reach is measured over every identified drug (2,099: verified, not a mixture, biologics included).

## Flag populations

| flag | featurisable, from EPC | featurisable, EPC or MoA | identified, EPC or MoA |
|---|---:|---:|---:|
| anticoagulant | 6 | 10 | 19 |
| antiplatelet | 9 | 9 | 9 |
| thrombolytic | 0 | 0 | 1 |
| thrombolytic_medrt_moa | 0 | 0 | 8 |
| nsaid | 21 | 21 | 21 |
| ssri | 8 | 8 | 8 |

## Cross-flag rules R-020..R-023 (blocked; supplied from Stockley ch.12/19)

Every pair of identified drugs whose flags satisfy the rule in some assignment.

| rule | needs | pairs | documented | undocumented | undocumented, DDInter covers both | undocumented, DDInter does not |
|---|---|---:|---:|---:|---:|---:|
| R-020 | anticoagulant × antiplatelet (ch.12 p.407) | 171 | 169 | 2 | 2 | 0 |
| R-021 | antiplatelet/thrombolytic × antiplatelet/thrombolytic (ch.19 p.813) | 45 | 42 | 3 | 3 | 0 |
| R-022 | antiplatelet/thrombolytic × nsaid (ch.19 p.813) | 209 | 205 | 4 | 4 | 0 |
| R-023 | antiplatelet/thrombolytic × ssri (ch.19 p.813) | 80 | 67 | 13 | 13 | 0 |
| any of R-020..R-023 | — | 496 | 475 | 21 | 21 | 0 |

Pairs in more than one rule count once on the 'any' row. The same counts restricted to featurisable drugs, and to the metabolic population:

| rule | featurisable: pairs / undocumented | metabolic population: pairs / undocumented |
|---|---:|---:|
| R-020 | 90 / 0 | 12 / 0 |
| R-021 | 36 / 3 | 3 / 0 |
| R-022 | 188 / 4 | 6 / 0 |
| R-023 | 72 / 11 | 18 / 1 |

**Sensitivity — thrombolytics from MED-RT MoA** (adds alteplase, reteplase, tenecteplase, anistreplase, streptokinase, but also plasminogen and defibrotide; not clean): pairs / undocumented: R-021 136 / 18; R-022 356 / 7; R-023 136 / 27.

**R-023 attribution.** FDA's EPC Serotonin Reuptake Inhibitor also holds trazodone and nefazodone, which are not selective. Pairs whose SRI side is only one of those two: 20 (13 undocumented); pairs through an SSRI: 60 (0 undocumented).


Undocumented cross-flag pairs:

- R-020 (2): aspirin + bivalirudin, bivalirudin + cangrelor
- R-021 (3): aspirin + cangrelor, cangrelor + ticagrelor, dipyridamole + ticlopidine
- R-022 (4): aspirin + cangrelor, bromfenac + eptifibatide, bromfenac + tirofiban, mefenamate + tirofiban
- R-023 (13): cangrelor + nefazodone, cangrelor + trazodone, dipyridamole + nefazodone, eptifibatide + nefazodone, eptifibatide + trazodone, nefazodone + prasugrel, nefazodone + ticlopidine, nefazodone + tirofiban, nefazodone + urokinase, prasugrel + trazodone, ticagrelor + trazodone, tirofiban + trazodone, trazodone + urokinase

## Shared-flag rules R-013..R-018 (draft)

| rule | needs | pairs | documented | undocumented | undocumented, DDInter covers both | undocumented, DDInter does not |
|---|---|---:|---:|---:|---:|---:|
| R-014 | qt_prolonging | 0 | 0 | 0 | 0 | 0 |
| R-015 | serotonergic | 903 | 866 | 37 | 37 | 0 |
| R-016 | cns_depressant | 528 | 423 | 105 | 105 | 0 |
| R-017 | nephrotoxic | 0 | 0 | 0 | 0 | 0 |
| R-018 | hyperkalaemic | 325 | 271 | 54 | 54 | 0 |

On the metabolic population (`make reach`, 304 drugs), undocumented pairs with both drugs flagged: R-014 0, R-015 0, R-016 0, R-017 0, R-018 0.
