# P2 x R2 on undocumented pairs between characterised drugs

Population: **12,670** undocumented pairs between D3-characterised drugs. R2 (active rules R-004/R-007/R-008) produces a **risk finding** on **1,126** of them — the headline definition, as in reports/r2_reach.md. Counting any finding, intended co-administration effects included, it is 1,127 (1 pair(s) with an intended-effect finding only). Every R2 count below is risk findings. P2: run 1 S0 model, seed 0, radius 2, reloaded; threshold: metrics.threshold_from_validation (F1-max) on S0 val — test is never read.

## butina

Threshold 0.2556. Scorable 9,513 (unscorable 3,157: a drug outside the split universe or with no fingerprint; 547 pairs with an R2 risk finding among them). Out of domain: 2697 (S0 model; training drugs are in domain by construction).

| | R2 risk finding | no R2 risk finding | total |
|---|---:|---:|---:|
| P2 above threshold | **162** | 1,306 | 1,468 |
| P2 below threshold | 417 | 7,628 | 8,045 |
| total | 579 | 8,934 | 9,513 |

P(P2 above | R2 risk finding) = 0.280; P(P2 above | no R2 risk finding) = 0.146.

S0 fold of the pairs P2 puts above threshold: S0 training negative (seen by P2, labelled 0) 155, involves a drug outside S0's training universe 719, test 142, train 325, val 127.

## fpident

Threshold 0.2571. Scorable 9,513 (unscorable 3,157: a drug outside the split universe or with no fingerprint; 547 pairs with an R2 risk finding among them). Out of domain: 2121 (S0 model; training drugs are in domain by construction).

| | R2 risk finding | no R2 risk finding | total |
|---|---:|---:|---:|
| P2 above threshold | **109** | 1,347 | 1,456 |
| P2 below threshold | 470 | 7,587 | 8,057 |
| total | 579 | 8,934 | 9,513 |

P(P2 above | R2 risk finding) = 0.188; P(P2 above | no R2 risk finding) = 0.151.

S0 fold of the pairs P2 puts above threshold: S0 training negative (seen by P2, labelled 0) 132, involves a drug outside S0's training universe 609, test 148, train 394, val 173.

## Ten pairs where P2 and an R2 risk finding agree (in both groupings; ranked by butina P2 probability)

68 pairs agree under both groupings.

| pair | P2 prob. | R2 finding(s) | S0 fold |
|---|---:|---|---|
| aprepitant + fosaprepitant | 0.930 | R-007 fosaprepitant → aprepitant (CYP3A) | involves a drug outside S0's training universe |
| fostamatinib + mobocertinib | 0.890 | R-008 mobocertinib → fostamatinib (CYP3A) | val |
| darunavir + posaconazole | 0.837 | R-007 posaconazole → darunavir (CYP3A) | involves a drug outside S0's training universe |
| mobocertinib + pirtobrutinib | 0.837 | R-007 pirtobrutinib → mobocertinib (CYP3A) | val |
| tacrolimus + zanubrutinib | 0.800 | R-008 zanubrutinib → tacrolimus (CYP3A) | involves a drug outside S0's training universe |
| clozapine + mexiletine | 0.789 | R-007 mexiletine → clozapine (CYP1A2) | train |
| phenobarbital + vardenafil | 0.741 | R-008 phenobarbital → vardenafil (CYP3A) | val |
| conivaptan + rifampin | 0.712 | R-008 rifampin → conivaptan (CYP3A) | test |
| posaconazole + sildenafil | 0.712 | R-007 posaconazole → sildenafil (CYP3A) | involves a drug outside S0's training universe |
| brigatinib + cilostazol | 0.710 | R-007 cilostazol → brigatinib (CYP3A) | test |

**Read with care.** (1) aprepitant + fosaprepitant is a prodrug and its active drug: both systems 'agree' on what is essentially one molecule, a shared failure mode, not confirmation. (2) In run 1, P2 is below B1 on the controlled stratum of S0 and S1 under both groupings and all three seeds, below it in every S0 cell, and never above it with an interval excluding zero where B1 is non-degenerate (results/p2_paired_v1.csv), so its score is largely a popularity signal, and R2 also fires more on well-characterised, busy drugs. Agreement is therefore not independent corroboration; the conditional rates above are its honest size. (3) Pairs whose S0 fold is 'test' or 'val' were never trained on; 'train' and 'S0 training negative' pairs were in P2's training pair space.
