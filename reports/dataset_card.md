# Dataset card

Generated from the store by `make card`. Every number below is computed; none is typed.

## Sources

- **DDInter2** 2.0 — as of 2026-11-20; CC BY-NC-SA 4.0 (non-commercial)
- **FDA:dd_index** 2023-06-05 — as of 2023-06-05; Public domain (US federal government work)
- **FDA:examples** 2026-05-29 — as of 2026-05-29; Public domain (US federal government work)

## Drugs

- Total drug records: **2292**
- ambiguous: 121
- unresolved: 70
- verified: 2101
- Verified, by modality / structure:
  - biologic/not_applicable: 249
  - mixture/not_applicable: 7
  - small_molecule/available: 1552
  - small_molecule/unavailable: 105
  - unknown/unavailable: 188
- Featurisable (verified small molecule with a structure): **1552**
- With a stored Representation (std-v2/rdkit-2026.09.2+feat-v2): 1528
- Covered by DDInter2: 1984
- Covered by FDA:dd_index: 25
- Covered by FDA:examples: 228

## Documented pairs

- Documented unordered pairs: **258946**
- both featurisable: 203414
- neither featurisable: 7923
- one featurisable: 47609
- Severity, verbatim from source (read only to define labels; never modelled):
  - Moderate: 160600
  - Major: 44937
  - Unknown: 42386
  - Minor: 10825
  - multiple values (each cited): 198
- Mechanism label support (DDInter actions, verbatim; a pair may carry several):
  - synergy: 118534
  - metabolism: 52866
  - unknown: 42417
  - antagonism: 18180
  - others: 16802
  - absorption: 9278
  - excretion: 3120
  - distribution: 1258
  - (no action label): 0

## Labels, base rate and degree

Primary label: **label_major**. `label_all` = any DDInter record. `label_major` = DDInter level Moderate or Major (any cited entry).

**The denominator, stated explicitly.** Base rate is compared against other papers, so it must be unambiguous:

```
base_rate = positives / ( C(drugs in the universe, 2) - excluded )
```

- `label_all` / `all_drugs`: universe = every drug appearing in at least one documented record, any modality (the recorded interaction graph) (1977 drugs, C = 1953276).
- `label_all` / `featurisable_graph`: universe = every FEATURISABLE drug appearing in at least one documented record whose other endpoint is also featurisable (the subgraph the structure-based models can see) (1510 drugs, C = 1139295).
- `label_major` / `all_drugs`: universe = every drug appearing in at least one documented record, any modality (the recorded interaction graph) (1977 drugs, C = 1953276).
- `label_major` / `featurisable_graph`: universe = every FEATURISABLE drug appearing in at least one documented record whose other endpoint is also featurisable (the subgraph the structure-based models can see) (1510 drugs, C = 1139295).

**Where the excluded pairs go.** A pair recorded only at Minor/Unknown is a positive under `label_all` and **excluded** under `label_major`: not a positive, and *not an eligible negative either* — it is subtracted from the denominator and E2 will never sample it as a negative. A recorded pair, whatever its grade, is never evidence of absence. Under `label_major` on the featurisable subgraph that is 46649 pairs removed from the negative pool.

| label | scope | drugs | positives | excluded | eligible pairs | base rate | zero-degree drugs | median degree | max degree |
|---|---|---|---|---|---|---|---|---|---|
| label_all | all_drugs | 1977 | 258946 | 0 | 1953276 | **0.13257** | 0 | 219 | 964 |
| label_all | featurisable_graph | 1510 | 203414 | 0 | 1139295 | **0.178544** | 6 | 242.0 | 873 |
| label_major | all_drugs | 1977 | 205735 | 53211 | 1900065 | **0.108278** | 67 | 175.0 | 848 |
| label_major | featurisable_graph | 1510 | 156765 | 46649 | 1092646 | **0.143473** | 66 | 195.0 | 732 |

For comparison, the same positives over the **wider** denominator (every structured drug in the store, including drugs appearing in no documented record, 1552 drugs, C = 1203576):

- `label_all`: 0.169008
- `label_major`: 0.135501

## Properties (D3) — coverage of the documented graph

- Retrieved claims: **425** over **228** drugs.
- By source: FDA:examples 394, FDA:dd_index 31
- By field: cyp_inhibitor 121, cyp_substrate 120, transporter_inhibitor 73, cyp_inducer 61, transporter_substrate 50
- Of the 1977 drugs in the documented graph, **214** have at least one retrieved property (10.8%); 213 of those are featurisable.
- Documented pairs with **both** endpoints characterised (Path A: R2 can corroborate the record; Path B, the undocumented pairs, is in reports/r2_reach.md): **13208** of 258946 (5.1%). One endpoint: 83196. Neither: 162542.

Coverage per field family, over drugs that have any claim at all. `complete` is never assigned: both FDA pages state they are not exhaustive, so a missing record means **no record found**, never "does not" (invariant 2).

- cyp_substrate: none 122, partial 106
- cyp_inhibitor: none 144, partial 84
- cyp_inducer: none 195, partial 33
- transporter_substrate: none 196, partial 32
- transporter_inhibitor: none 187, partial 41
- pd_flag: none 228
- target: none 228
- moa: none 228

### Known gaps in the characterised universe

Accepted, with the reason. A gap that closes shows a non-zero claim count.

- **apixaban** — D3 claims now: 0. Not in the FDA DDI tables. Its CYP3A / P-gp substrate status is stated in the Eliquis label, and extracting properties from label prose is a different problem from parsing the FDA tables; label parsing is out of scope. Accepted gap (2026-11-21).

### Label support (distinct drugs, not claims)

A label with a handful of positive drugs cannot be learned; this table is where that is decided, before any model runs.

| enzyme | substrate | inhibitor | inducer |
|---|---|---|---|
| CYP1A2 | **11** (strong 8, moderate 3) | **10** (strong 1, moderate 5, weak 4) | **3** (moderate 3) |
| CYP2B6 | **2** (strong 1, moderate 1) | **4** (weak 4) | **8** (strong 1, moderate 2, weak 5) |
| CYP2C8 | **9** (strong 2, moderate 7) | **10** (strong 1, moderate 5, weak 4) | **1** (moderate 1) |
| CYP2C9 | **5** (strong 1, moderate 4) | **9** (moderate 3, weak 6) | **8** (moderate 2, weak 6) |
| CYP2C19 | **6** (strong 2, moderate 4) | **9** (strong 4, moderate 3, weak 2) | **7** (strong 1, moderate 4, weak 2) |
| CYP2D6 | **16** (strong 8, moderate 8) | **21** (strong 5, moderate 6, weak 10) | 0 |
| CYP3A | **60** (strong 40, moderate 20) | **45** (strong 14, moderate 11, weak 20) | **27** (strong 8, moderate 11, weak 8) |

| transporter | substrate | inhibitor |
|---|---|---|
| P-gp | 5 | 20 |
| BCRP | 2 | 19 |
| OATP1B1 | 13 | 6 |
| OATP1B3 | 12 | 5 |
| OATP1B | 1 | 2 |
| OAT1 | 4 | 1 |
| OAT3 | 10 | 4 |
| OCT2 | 1 | 4 |
| MATE1 | 1 | 6 |
| MATE2-K | 1 | 6 |

### label_all — all_drugs

- degree (drugs with ≥1 positive): drugs 1977, min 1, median 219, mean 261.96, p90 582, p99 831, max 964
- highest degree: dexamethasone (964), citalopram (947), carbamazepine (937), clozapine (928), phenytoin (925), tacrolimus (913), warfarin (888), ciprofloxacin (886), sertraline (884), cyclosporine (882)

```
         1 | #####                                    67
       2-3 | ###                                      45
       4-7 | ###                                      36
      8-15 | ###                                      48
     16-31 | ########                                 108
     32-63 | ###########                              154
    64-127 | ################                         230
   128-255 | ##############################           426
   256-511 | ######################################## 568
  512-1023 | #####################                    295
```

### label_all — featurisable_graph

- degree (drugs with ≥1 positive): drugs 1504, min 1, median 242.0, mean 270.5, p90 567, p99 780, max 873
- highest degree: citalopram (873), carbamazepine (862), phenytoin (833), dexamethasone (821), venlafaxine (810), sertraline (807), clozapine (806), quetiapine (800), diltiazem (800), fentanyl (794)

```
         1 | ###                                      35
       2-3 | ##                                       23
       4-7 | ##                                       26
      8-15 | ##                                       27
     16-31 | #######                                  84
     32-63 | #########                                117
    64-127 | #############                            157
   128-255 | #########################                312
   256-511 | ######################################## 497
  512-1023 | ##################                       226
```

### label_major — all_drugs

- degree (drugs with ≥1 positive): drugs 1910, min 1, median 175.0, mean 215.43, p90 473, p99 670, max 848
- highest degree: clozapine (848), ozanimod (770), ketoconazole (740), phenytoin (736), idelalisib (729), voclosporin (722), tacrolimus (721), efavirenz (715), clomipramine (714), phenobarbital (707)

```
         1 | #####                                    71
       2-3 | ####                                     54
       4-7 | ###                                      43
      8-15 | ###                                      48
     16-31 | #########                                124
     32-63 | ###########                              160
    64-127 | ##################                       254
   128-255 | ###############################          444
   256-511 | ######################################## 568
  512-1023 | ##########                               144
```

### label_major — featurisable_graph

- degree (drugs with ≥1 positive): drugs 1444, min 1, median 195.0, mean 217.13, p90 454, p99 616, max 732
- highest degree: clozapine (732), ketoconazole (665), phenobarbital (664), phenytoin (659), clomipramine (658), nefazodone (653), efavirenz (649), aripiprazole (647), carbamazepine (641), fluphenazine (637)

```
         1 | ###                                      36
       2-3 | ##                                       28
       4-7 | ##                                       29
      8-15 | ##                                       28
     16-31 | #########                                105
     32-63 | ###########                              125
    64-127 | #################                        199
   128-255 | ############################             322
   256-511 | ######################################## 468
  512-1023 | #########                                104
```
