# Local DDI validation

Verified on 23 November 2026 and re-verified on 24 November 2026 with Windows CPython 3.12.10 and the dependencies pinned in `webapp/requirements-local.txt`. The isolated branch begins at `b9fd20d` and uses the original database read-only. The separate Render worktree and deployment remained outside this milestone.

The 24 November pass added the launcher, the Architecture & subsystems view and its tests, re-ran the suites, repeated the browser acceptance against a real Chromium, and characterised a transport anomaly that proved to originate outside the application. Its results are in [the 24 November section](#24-november-re-verification).

## Reproduction commands

Start in the isolated worktree. The inherited test harness can create a scratch store, so point `DDI_DB` to an isolated path. The unified adapter uses `DDI_UNIFIED_DB` or its original read-only snapshot default.

```powershell
$env:DDI_OFFLINE = '1'
$env:OMP_NUM_THREADS = '1'
$env:OPENBLAS_NUM_THREADS = '1'
$env:PYTHONUTF8 = '1'
New-Item -ItemType Directory -Force .cache | Out-Null
$tempRoot = ((Resolve-Path .cache).Path -replace '\\','/')
$env:DDI_DB = "sqlite:///$tempRoot/test-store.sqlite"
python -B -m pytest -p no:cacheprovider -q `
  tests/test_p1.py tests/test_chembl_property_ml.py tests/test_direct_ddi_review.py `
  tests/test_drug_groups.py tests/test_drug_group_gate.py tests/test_drug_group_filtered.py `
  tests/test_pairwise.py tests/test_final_abstention.py tests/test_final_run2.py tests/test_ui.py `
  --basetemp .cache/pytest-core
python -B -m pytest -p no:cacheprovider -q `
  tests/test_unified_parity.py tests/test_unified_api.py tests/test_unified_ui.py `
  tests/test_local_workbench.py --basetemp .cache/pytest-workbench-final
node --check webapp/static/app.js
node --check webapp/static/workbench.js
```

For the optional research suite, keep the same scratch database setting and point pytest's temp output into the integration worktree.

```powershell
Push-Location ..\direct-ddi-generalization
python -B -m pytest -p no:cacheprovider -q tests/test_cyp3a_substrate.py `
  tests/test_exposure_feasibility.py tests/test_pk_expanded.py tests/test_pk_reference_review.py `
  --basetemp '../unified-ddi-local-final/.cache/pytest-optional'
Pop-Location
```

## Measured process and request cost

An isolated Windows server process at port 5062 used the same read-only configuration. Readiness is time from process spawn to successful health response. Windows working set is resident memory for that Python process. Times include local HTTP and vary with caching and CPU load.

| Request | Unique pairs | Wall time | Working set after request | Peak working set |
| --- | ---: | ---: | ---: | ---: |
| Cold process to readiness | — | 3.194 s | 216.54 MiB | — |
| Cold econazole + triazolam | 1 | 23.124 s | 512.54 MiB | 994.31 MiB |
| Warm repeat of the same pair | 1 | 0.282 s | 517.21 MiB | 994.31 MiB |
| Four-drug preset, including first use of the other P2 validation setting | 6 | 26.550 s | 517.61 MiB | 1,005.93 MiB |
| Six-drug preset with both settings warm | 15 | 2.077 s | 523.17 MiB | 1,005.93 MiB |

On the cold pair, direct P2 consumed 21.567 s for benchmark and validation work. On the first four-drug test it used 25.630 s. The six-pair response compressed from 553,568 to 150,358 bytes, and the 15-pair response from 1,197,817 to 307,125 bytes. The alternate S0 grouping replay took 31.061 s on its first request. The curated FDA replay took 5.594 s. These are separate optional calls. The browser timeout is 200 seconds, the FDA subprocess has a 35-second hard limit, and the main P2 loop checks the configured analysis budget between pairs.

## Standalone parity and live acceptance

| Case | Verified outcome |
| --- | --- |
| Itraconazole + midazolam | DDInter record and retrieved-mechanism tier. A molecular P1 diagnostic is available separately while the pair assessor remains uninvoked. |
| Econazole + triazolam | P1 0.9608704787477416, threshold 0.6443414492336824, nearest training Tanimoto 0.7142857313156128. R-007 tier 3 with independent FDA substrate evidence. |
| Ondansetron + meclizine | Meclizine hERG 0.8102675135189906 with eligible group premise. DG-002 survives. Predicted SERT stays excluded. |
| Imipramine + apixaban | v1 DG-004 hypothesis is withheld by the v1.1 SERT gate. |
| Caffeine + apixaban | Insufficient evidence. Caffeine is a development identity for group inference. |
| Fluoxetine + imipramine + apixaban + caffeine | Six distinct pairs, including documented and withheld outcomes. |
| Six-drug preset | Fifteen unique pairs. |
| Direct P2 | Econazole + triazolam 0.16970387243735766 and ondansetron + meclizine 0.42985842985842987, both at threshold 0.25557011795543905. |
| Original S0 grouping replay | For econazole + triazolam, scores 0.16970387243735766 Butina and 0.5442583732057416 fingerprint-identical, with thresholds 0.25557011795543905 and 0.2571428571428571. |
| Ketoconazole + maribavir | Reference v1 returns a missed effect, AUC ratio 1.53 with 90% interval [1.44, 1.63] in the measured regimen. |
| Ketoconazole + seladelpar, FDA replay | The baseline ladder has no rule finding. The retrieved substrate overlay adds R-007. The substrate ML artifact stays withheld. |

The inherited parity assertions compare whole CLI output, rule IDs and tiers, exact P1 and group decisions, applicability and direct P2 scores to their standalone entry points. The new tests exercise real structure PNGs, heatmap input, R2 audit rows, and missing assets and database paths.

## Artifacts and scope

The pre/post audit matched 532 source, model, database, report and existing experimental artifacts by SHA-256. It covered all 369 group-manifest entries, the original P1 and viewer manifest and the direct follow-up manifest, with duplicate paths counted once. SQLite `quick_check` returned `ok` using `mode=ro`. The snapshot contains 2,297 drug rows, 258,946 documented pair rows, 655 claims and 3,042 fingerprint rows. Its SHA-256 is `200e6327d327b5a9760332630b0a9a12dc06cc955388d81dc2ea3f6f014f6e24`. The original branches and existing experimental work stayed in place.

The acceptance checks used offline mode. Live upstream RxNorm and PubChem calls were unnecessary for these cases and were not performance-tested. Clinical generalisation and outcomes remain outside the validation scope. [System audit](COMPLETE_DDI_SYSTEM_AUDIT.md)

## 24 November re-verification

### Tests

Run from the integration worktree with `DDI_DB` pointed at a scratch path, as above. Counts are the pytest summary lines.

| Suite | Result |
| --- | --- |
| **Whole repository, `pytest` with no selection** | **1,141 passed, 20 skipped, 0 failed (295 s)** |
| Core subsystems: `test_p1`, `test_chembl_property_ml`, `test_direct_ddi_review`, `test_drug_groups`, `test_drug_group_gate`, `test_drug_group_filtered`, `test_pairwise`, `test_final_abstention`, `test_final_run2`, `test_ui` | 113 passed, 5 skipped (86 s) |
| Integration: `test_unified_parity`, `test_unified_api`, `test_unified_ui`, `test_local_workbench`, `test_ui`, including the three new catalogue tests | 95 passed (146 s) |
| `node --check` on `app.js` and `workbench.js` | both pass |

The skips are the inherited optional cases, unchanged; nothing was skipped to make a run green and no assertion was weakened. One inherited test needed a genuine update: `test_every_nav_tab_has_a_matching_panel` pins the exact set of tabs, and the new Architecture view legitimately adds one. It still asserts an exact set, now of eight, and still requires every tab to have a matching panel.

The three new tests assert that the Architecture view lists every route with a valid status and complete fields, that **every metric it displays equals the value in the frozen evaluation bundle** rather than a literal in the source, and that the catalogue stays absent from the public deployment profile.

### Guided-demo presets

Every preset was run against a live server started by the harness, called the way a browser calls it. A preset passes only if each outcome its description claims actually appears in the counts and no subsystem reports an error. **7 of 7 behaved as documented.**

| Preset | Drugs | Pairs | Outcome observed | Wall |
| --- | --- | ---: | --- | ---: |
| Documented interaction | itraconazole + midazolam | 1 | 1 documented, 1 retrieved-premise mechanism | 14.58 s (cold P2) |
| ML-supported CYP3A4 hypothesis | econazole + triazolam | 1 | 1 predicted-premise mechanism, no record | 0.38 s |
| Filtered drug-group hypothesis | ondansetron + meclizine | 1 | 1 group candidate past the gate, 1 P2 signal | 0.25 s |
| Withheld class-based hypothesis | imipramine + apixaban | 1 | 1 withheld candidate, reason shown | 0.27 s |
| Abstention | caffeine + apixaban | 1 | 1 insufficient evidence | 0.23 s |
| Multi-drug screening | fluoxetine + imipramine + apixaban + caffeine | 6 | 2 documented, 1 mechanism, 2 withheld, 3 insufficient | 18.08 s (second P2 setting) |
| Six-drug screening | the above plus ondansetron + meclizine | 15 | 6 documented, 1 mechanism, 1 group candidate, 3 withheld, 4 P2 signals, 6 insufficient | 1.11 s |

Each run is live inference; nothing is replayed from a stored result. The six-drug case enumerates fifteen pairs and produces no combined score, by design.

### Browser acceptance

Driven over the Chrome DevTools Protocol against a real headless Chromium (`scripts/browser_acceptance.py`, run as `python -P scripts/browser_acceptance.py 5062`), against a server started by `start_local_ddi.ps1`: **30 of 30 checks passed**. It covers all eight tabs, a live four-drug run, four RDKit depictions at their natural size, twelve Tanimoto heatmap cells, six network edges and four nodes, the R-007 mechanism on the selected pair, score-versus-threshold markers, seven timed stages, the frozen evaluation figures, and the full subsystem catalogue. Two checks are worth naming: the rendered page is scanned for the forbidden phrasing "no interaction expected", and all eighteen frozen metric values are compared against `/api/subsystems` so the page cannot drift from the artifacts. Layout was checked at 412 px with no horizontal overflow. Screenshots are in `.cache/screenshots/`.

### Launcher

`start_local_ddi.ps1` verifies the interpreter version, eight packages, five artifacts and the port, then starts the server and prints the URL. `-CheckOnly` exits after the checks. It installs nothing and creates nothing. Verified both ways: with every dependency present it reports all checks passed, and when the probe cannot see the packages it fails closed, names each one and exits non-zero rather than starting.

### Measured cost, 24 November

A fresh server process started by the measurement harness on port 5063, so startup is timed from a cold interpreter. Resident and peak are the Windows working set of that process. Wire is what crosses the socket with gzip, as a browser receives it; raw is the uncompressed JSON.

| Request | Pairs | Wall | Wire / raw | Resident | Peak |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cold start to ready | — | 3.23 s | — | 216.8 MiB | — |
| Cold two drugs, first P2 benchmark load | 1 | 15.88 s | 50 / 143 KiB | 514.3 MiB | 994.3 MiB |
| Warm two drugs | 1 | 0.19 s | 50 / 143 KiB | 523.9 MiB | 994.3 MiB |
| Documented pair, itraconazole + midazolam | 1 | 0.20 s | 50 / 131 KiB | 524.0 MiB | 994.3 MiB |
| Four drugs, first use of the second P2 setting | 6 | 18.42 s | 147 / 541 KiB | 532.5 MiB | 1,008.7 MiB |
| Six drugs | 15 | 1.16 s | 300 / 1,170 KiB | 530.0 MiB | 1,008.7 MiB |
| Six drugs, repeated | 15 | 1.25 s | 300 / 1,170 KiB | 530.2 MiB | 1,008.7 MiB |

The two long requests are each a one-off benchmark load inside the P2 subsystem, not a per-request cost: the same six-drug analysis that follows them completes in about 1.2 s. Warm per-pair cost is roughly 0.08 s. Peak working set stays near 1 GiB on a 16 GiB laptop, and no GPU is used anywhere. Warming both P2 settings before a presentation, as the demo guide says, removes both delays from the live demonstration.

### Transport anomaly, and why it is not an application fault

A fraction of local POST requests to `/api/analyse` are reset by the peer roughly nineteen to twenty seconds in, after the server has already logged `200`. The investigation and its conclusion:

| Observation | Measurement |
| --- | --- |
| `/api/analyse`, four drugs, repeated | 7 of 8 succeeded in ~0.5 s; one failed at 19.50 s |
| `/api/evaluation` and `/api/subsystems`, 40 requests | 40 of 40 succeeded in ~0.02 s |
| The same analysis in-process, no HTTP, 8 repeats | 16.45 s once for the P2 benchmark load, then 0.51–0.58 s, never a stall |
| Server-side stage timeline on a slow request's successful twin | 1.3 s total |
| **Control: a bare stdlib `ThreadingHTTPServer` on another port, serving a fixed 156 KB body, no application code** | **10 of 12 succeeded; 2 failed at ~18.95 s with the identical reset** |

The control reproduces the failure with none of this project's code, so the cause is below the application layer on this host — most plausibly local security software inspecting POST bodies. It is not size-dependent: a 150 KB gzip response fails as readily as a 1.2 MB one. An HTTP/1.1 keep-alive change was tried and did not affect it, and was reverted rather than left in place with a misleading justification.

The remedy in the application is one transparent retry in the page, taken only when `fetch` rejects at the network level — never on an HTTP error status, which is a real answer from the server, and never on the user's own timeout. The analysis is read-only and idempotent, so a repeat cannot change any result. Browsers request gzip, so a six-drug response travels as 307 KB rather than 1.2 MB.

### Mechanism exploration (added on `research/ddi-mechanism-exploration`)

The optional route is covered by `tests/test_mechanism_exploration.py` — **30 test cases, all
passing** — and by `scripts/browser_exploration.py`, **31/31 checks on real Chromium**.

The property that matters most is that the validated pipeline is untouched. Two independent
checks:

| Check | Result |
| --- | --- |
| Seven analysis requests run on `research/unified-ddi-local-final` and on this branch, normalised and SHA-256 hashed | **7/7 identical** |
| Running exploration between two analyses of the same pair, then comparing (a test, so it runs on every change) | identical |
| Main dashboard browser acceptance re-run on this branch | 30/30 |

An earlier version of that second test compared raw JSON and failed. The investigation found
the only differing field was `p2.elapsed_s`, which also differs between two consecutive
analyses with nothing in between — a wall-clock reading, not a state leak. The test now
strips measured durations at any depth and compares everything else exactly.

Two inherited tests needed a genuine update, both exact-set assertions that the new route
legitimately extends:

- `test_there_are_no_write_endpoints` asserted the only POST was `/api/analyse`. `/api/explore`
  is a POST for the same reason — a drug list belongs in a body, not a URL — and writes
  nothing. The allowlist is now `{"/api/analyse", "/api/explore"}`, still exact, and the
  `PUT`/`PATCH`/`DELETE` assertion is untouched. Rather than only permitting the endpoint, a
  new test asserts the point directly: the SQLite store and the P1 artifact are SHA-256
  identical after exploration has run, and no `-wal` or `-journal` file is left behind.
- `test_every_nav_tab_has_a_matching_panel` was already updated for the Architecture tab in
  the previous milestone and is unchanged here.

Behaviour across the four pair categories, each verified by test and by hand:

| Pair | Record | Baseline | Exploration | Verdict |
| --- | --- | --- | --- | --- |
| atorvastatin + montelukast | documented, mechanism `unknown` | P1 suppressed, 0 findings | P1 ran, both drugs abstained, 0 findings | `no_mechanism` |
| itraconazole + midazolam | documented, mechanism stated | P1 suppressed, 1 finding (tier 2) | identical finding, 0 new | `agrees_with_baseline` |
| econazole + triazolam | not documented | P1 ran, 1 finding (tier 3) | identical | `agrees_with_baseline` |
| caffeine + apixaban | not documented | 0 findings | 0 findings | `no_mechanism` |

For the motivating pair, exploration ran P1 and still abstained: montelukast is outside the
applicability domain (nearest training Tanimoto 0.2571 against a floor of 0.30) and
atorvastatin's partner carries no independently retrieved FDA substrate claim for the CYP3A
endpoint. The output names the premise each near-miss rule lacked — a `cyp_inhibitor` claim for
R-007, a `transporter_inhibitor` claim for R-004 — alongside the substrate claims that were
present. P2 was not called and its domain and threshold are untouched. Full account in
[MECHANISM_EXPLORATION.md](MECHANISM_EXPLORATION.md).

### Integrity and isolation

Eighty-eight protected artifacts — the 165,847,040-byte SQLite snapshot, every model file in the integration worktree, the original P1 artifact in the main repository, and the committed `splits/v1/` — were hashed with SHA-256 before and after this milestone and are **byte-identical**. The store's SHA-256 remains `200e6327d327b5a9760332630b0a9a12dc06cc955388d81dc2ea3f6f014f6e24`. One test run was started with `DDI_DB` pointed at the production store, caught immediately, stopped, and the store's hash re-verified unchanged before any further work; every later run used a scratch path.

`main`, `research/unified-ddi-deployment`, `research/unified-ddi-dashboard`, `research/drug-group-classification` and `research/direct-ddi-generalization` are at their original commits and were not merged into. The `direct-ddi-generalization` worktree carries uncommitted research work that predates this milestone; it was read for the optional replays and left exactly as found.
