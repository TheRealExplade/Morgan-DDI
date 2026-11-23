# P2 x R2 on undocumented pairs between characterised drugs

Population: **23,569** undocumented pairs between D3-characterised drugs. R2 (active rules R-004/R-007/R-008) produces a **risk finding** on **2,474** of them — the headline definition, as in reports/r2_reach.md. Counting any finding, intended co-administration effects included, it is 2,476 (2 pair(s) with an intended-effect finding only). Every R2 count below is risk findings. P2: run 1 S0 model, seed 0, radius 2, reloaded; threshold: metrics.threshold_from_validation (F1-max) on S0 val — test is never read.

## butina

Threshold 0.2556. Scorable 17,720 (unscorable 5,849: a drug outside the split universe or with no fingerprint; 989 pairs with an R2 risk finding among them). Out of domain: 4906 (S0 model; training drugs are in domain by construction).

| | R2 risk finding | no R2 risk finding | total |
|---|---:|---:|---:|
| P2 above threshold | **358** | 2,094 | 2,452 |
| P2 below threshold | 1,127 | 14,141 | 15,268 |
| total | 1,485 | 16,235 | 17,720 |

P(P2 above | R2 risk finding) = 0.241; P(P2 above | no R2 risk finding) = 0.129.

S0 fold of the pairs P2 puts above threshold: S0 training negative (seen by P2, labelled 0) 258, involves a drug outside S0's training universe 1107, test 258, train 588, val 241.

## fpident

Threshold 0.2571. Scorable 17,720 (unscorable 5,849: a drug outside the split universe or with no fingerprint; 989 pairs with an R2 risk finding among them). Out of domain: 3254 (S0 model; training drugs are in domain by construction).

| | R2 risk finding | no R2 risk finding | total |
|---|---:|---:|---:|
| P2 above threshold | **296** | 2,306 | 2,602 |
| P2 below threshold | 1,189 | 13,929 | 15,118 |
| total | 1,485 | 16,235 | 17,720 |

P(P2 above | R2 risk finding) = 0.199; P(P2 above | no R2 risk finding) = 0.142.

S0 fold of the pairs P2 puts above threshold: S0 training negative (seen by P2, labelled 0) 199, involves a drug outside S0's training universe 1239, test 250, train 630, val 284.

## Ten pairs where P2 and an R2 risk finding agree (in both groupings; ranked by butina P2 probability)

167 pairs agree under both groupings.

| pair | P2 prob. | R2 finding(s) | S0 fold |
|---|---:|---|---|
| aprepitant + fosaprepitant | 0.930 | R-007 fosaprepitant → aprepitant (CYP3A) | involves a drug outside S0's training universe |
| rifabutin + rifampin | 0.930 | R-008 rifampin → rifabutin (CYP3A) | involves a drug outside S0's training universe |
| fostamatinib + mobocertinib | 0.890 | R-008 mobocertinib → fostamatinib (CYP3A) | val |
| mobocertinib + vincristine | 0.890 | R-008 mobocertinib → vincristine (CYP3A) | val |
| ritonavir + telithromycin | 0.890 | R-007 telithromycin → ritonavir (CYP3A) | test |
| mobocertinib + vinblastine | 0.854 | R-008 mobocertinib → vinblastine (CYP3A) | val |
| darunavir + posaconazole | 0.837 | R-007 posaconazole → darunavir (CYP3A) | involves a drug outside S0's training universe |
| dutasteride + mobocertinib | 0.837 | R-008 mobocertinib → dutasteride (CYP3A) | val |
| mobocertinib + pirtobrutinib | 0.837 | R-007 pirtobrutinib → mobocertinib (CYP3A) | val |
| nelfinavir + posaconazole | 0.837 | R-007 posaconazole → nelfinavir (CYP3A) | involves a drug outside S0's training universe |

**Read with care.** (1) aprepitant + fosaprepitant is a prodrug and its active drug: both systems 'agree' on what is essentially one molecule, a shared failure mode, not confirmation. (2) In run 1, P2 is below B1 on the controlled stratum of S0 and S1 under both groupings and all three seeds, below it in every S0 cell, and never above it with an interval excluding zero where B1 is non-degenerate (results/p2_paired_v1.csv), so its score is largely a popularity signal, and R2 also fires more on well-characterised, busy drugs. Agreement is therefore not independent corroboration; the conditional rates above are its honest size. (3) Pairs whose S0 fold is 'test' or 'val' were never trained on; 'train' and 'S0 training negative' pairs were in P2's training pair space.
