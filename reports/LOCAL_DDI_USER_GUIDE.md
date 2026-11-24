# Local DDI Research Workbench

Use this workbench on the Windows laptop at [http://127.0.0.1:5058/](http://127.0.0.1:5058/). The original SQLite snapshot lives in the Morgan repository. The workbench uses it read-only and uses the existing frozen models. This is a university research demonstration.

## Start and stop on Windows

The simplest route is the launcher, which checks the interpreter, every required package and every configured artifact before it starts anything, then prints the address to open:

```powershell
Set-Location 'C:\Users\amand\Desktop\CollegeStuff\Capstone\Morgan\.cache\unified-ddi-local-final'
.\start_local_ddi.ps1
```

It opens on [http://127.0.0.1:5058/](http://127.0.0.1:5058/). Use `-Port 5060` for a different port, `-Python <path>` for a specific interpreter, and `-CheckOnly` to run the checks and exit without starting the server. The launcher installs nothing and creates nothing: if a package or artifact is missing it names the problem and stops, because an auto-created empty `data\ddi.sqlite` has caused a false test failure before. Stop the server with **Ctrl+C**.

To launch by hand instead, use the project’s tested Windows CPython 3.12 environment. The frozen models were verified with RDKit 2026.9.2, scikit-learn 1.6.1, NumPy 1.26.4, SciPy 1.15.2 and XGBoost 3.4.1.

```powershell
Set-Location 'C:\Users\amand\Desktop\CollegeStuff\Capstone\Morgan\.cache\unified-ddi-local-final'
$env:DDI_UNIFIED_HOST = '127.0.0.1'
$env:DDI_UNIFIED_PORT = '5058'
$env:DDI_UNIFIED_DB = (Resolve-Path ..\..\data\ddi.sqlite).Path
$env:DDI_UNIFIED_CACHE = (Resolve-Path ..\http).Path
$env:DDI_UNIFIED_OFFLINE = '1'
$env:OMP_NUM_THREADS = '1'
$env:OPENBLAS_NUM_THREADS = '1'
python -B -m webapp.app
```

Keep the terminal open and stop the server with **Ctrl+C**. For a fresh interpreter environment, run `py -3.12 -m venv .venv` from the worktree and `.venv\Scripts\python.exe -m pip install -r webapp\requirements-local.txt`. Substitute `.venv\Scripts\python.exe` for `python` in the launch command. No frontend build, cloud account or external service is needed to run the offline demo.

Leave the program bound to `127.0.0.1` so access stays on the laptop. Optional `DDI_UNIFIED_P1`, `DDI_UNIFIED_GROUPS` and `DDI_UNIFIED_RESEARCH` variables select paths to the original artifacts. The default research path is the sibling `direct-ddi-generalization` worktree, which supplies the optional human PK and curated substrate replays. The original P2 boosters and splits load from the local integration worktree. Account for the first load of these artifacts before presenting.

The default offline mode checks the SQLite identity index and the existing API cache. Setting `DDI_UNIFIED_OFFLINE='0'` and restarting permits the existing resolver to contact RxNorm and PubChem for cache misses. The molecular view identifies the route used. It shows API resolver mode when networking is permitted, since that route can use its replay cache too. Group, P1, P2, study lookup and result rendering use local artifacts.

## Run and inspect an analysis

1. Enter 2–6 drug names with **Enter** or **Add**. Remove a name with **×**. An unresolved or ambiguous identity is kept separate from the verified pair count. Try a canonical ingredient name if a brand is absent from the offline index.
2. Select **Analyze**. The result opens in **Pairwise findings**. Use the network edges or list to change the selected pair. Nodes open **Molecular processing**. Colors identify the leading evidence route.
3. Within a pair, inspect DDInter coverage and citation, the R2/P1 ladder, group candidates and any withheld hypotheses, direct P2, measured PK references where present, and the research summary. **How did the system reach this result?** follows the actual recorded decisions. R2 and DG audit panels show available and missing premises. Evidence tiers describe the route.
4. Under **Molecular processing**, inspect the RDKit drawing, SMILES, source IDs, descriptors, and the fingerprint bit grid. Select a Tanimoto heatmap cell to reopen its pair. The heatmap measures structural similarity.
5. Under **Model inference**, inspect pair-specific P1 and separate per-drug molecular diagnostics. The score bar and gold mark compare each model’s actual score to its frozen cutoff. Inspect **Group**, **Model status** and **Gate** together. A development identity can supply a retrieved assay premise while its model score is withheld.
6. **Pipeline trace** shows actual stage timings and the selected pair’s decision flow. **Evidence & conflicts** shows site sources, overlap qualifications and reasons for abstention.
7. **Research evaluation** shows the assay panel metrics, split-aware P2 comparisons, PK audits and the historical 331-to-23 candidate partition. An on-demand FDA substrate example runs the existing replay. Pair detail also offers the original S0 P2 by grouping; its first request loads an additional benchmark.
8. **Mechanism exploration** (optional, inside a pair's detail). When DDInter holds a record, the validated pipeline gives it priority and does not run P1 for that pair — so a record whose mechanism is `unknown` produces no mechanistic reasoning at all. **Explore possible mechanisms** re-runs the rule route with that one suppression lifted and nothing else changed, and shows the retrieved record and the research output side by side. It is a hypothesis generator, never evidence: it cannot change the record, its severity or its tier, a half-matched rule still never fires, and abstention is a normal result. Use it on documented pairs whose mechanism the source did not state. [Details](MECHANISM_EXPLORATION.md)
9. **Architecture & subsystems** explains the whole project rather than one analysis: a diagram of how a request flows, what each status word means, which routes are live, experimental, withheld, evaluation-only or historical, and a card per subsystem giving its input and output, method, measured scope, contribution, known failure modes and the most valuable next improvement. Its numbers are read from the same frozen artifacts as **Research evaluation**, so the two cannot disagree. Start here to understand what the system is; use the other tabs to see what it did.

**Guided demo** presets fill the input list and provide a pointer for the next view. **Analyze** executes the local models each time. [Demo sequence](LOCAL_DDI_DEMO_GUIDE.md)

## Diagnose an unavailable subsystem

- Check [local health](http://127.0.0.1:5058/api/health) and the launch terminal. Startup requires the original database. The identity index must contain rows. Missing optional assets leave the other routes available.
- A long first request is usually P2 loading its frozen features and validation data. Wait for the result. The server admits one analysis or replay at a time. Re-submit when a busy message clears.
- When a pair has a DDInter record, the baseline may omit P1 pair assessment while the molecular diagnostic still shows that drug’s status. Missing evidence and abstentions reflect data or model scope. The hierarchy never calculates a combined clinical score.
- When a model fails to load, verify the file path and the tested dependency versions. For the FDA substrate replay, also check the sibling research worktree. Optional replay errors include their cause.
- If port 5058 is in use, set `DDI_UNIFIED_PORT` to a free local port, restart, and open the corresponding localhost address. `start_local_ddi.ps1 -Port <n>` checks the port before starting and refuses rather than failing halfway.
- If **Analyze** reports that the connection dropped, press it again. On this laptop a small fraction of local POST requests are reset about nineteen seconds in, by something outside the application — a bare Python HTTP server serving a fixed response reproduces it, so it is not a fault in the workbench. The page already retries once by itself, and the analysis is read-only, so repeating it cannot change a result. [Measurements](LOCAL_DDI_VALIDATION.md)

See the [scientific system audit](COMPLETE_DDI_SYSTEM_AUDIT.md) and [validation report](LOCAL_DDI_VALIDATION.md) for benchmark scope, checksums and measured timings.
