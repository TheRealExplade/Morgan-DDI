# Six-minute capstone demo

Start the server before the presentation at [http://127.0.0.1:5058/](http://127.0.0.1:5058/). Warm the P2 settings by analyzing **Econazole + triazolam** and the **four-drug preset**. The initial benchmark load and the first evaluation of each setting take longer than subsequent analyses.

```powershell
Set-Location 'C:\Users\amand\Desktop\CollegeStuff\Capstone\Morgan\.cache\unified-ddi-local-final'
.\start_local_ddi.ps1
```

The launcher verifies the interpreter, packages, artifacts and port before starting, and prints the address. If **Analyze** ever reports a dropped connection, press it again — the page also retries once on its own. That reset originates outside the application and is reproducible with a bare Python HTTP server on this laptop.

| Time | Action | Expected observation |
| --- | --- | --- |
| 0:00–0:50 | Start in **Input & overview**. Enter `itraconazole` and `midazolam` or use **Documented interaction**. Analyze. | The selected pair has a DDInter record and a retrieved-premise R2 mechanism. The source record and tier identify how each piece of evidence was obtained. |
| 0:50–2:00 | Use **ML-supported CYP3A4 hypothesis**. Expand R-007 and **How did the system reach this result?** Then open **Model inference**. | Econazole P1 is 0.96087 at 0.64434 with nearest-training similarity 0.7143. FDA substrate evidence supports the directed R-007, tier 3. The diagnostic estimates a laboratory property, and the separate original pair eligibility admits the premise. |
| 2:00–2:50 | Analyze `ondansetron` and `meclizine`. Open **All four group-rule checks** and find DG-002. | The hERG hypothesis survives. Meclizine’s score is 0.81027. Its predicted SERT score is visible with GATE-3 exclusion. hERG current-block membership supplies a research premise. Clinical QT and pair precision remain unestablished. |
| 2:50–3:30 | Run `imipramine` and `apixaban`, then `caffeine` and `apixaban`. | The former shows a withheld DG-004 candidate. The latter shows how a development identity and incomplete rules can leave insufficient evidence. Neither display establishes absence of an interaction. |
| 3:30–4:40 | Run the four-drug preset. Click an edge, then a node. Use a heatmap cell to jump back to a pair. | Four resolved identities, six edges and six unique pair assessments. The structure drawing, fingerprints and Tanimoto values are generated from the real inputs. |
| 4:40–5:30 | Open **Pipeline trace** and **Research evaluation**. | Actual elapsed times, 331 → 23 filtering, P1 assay AUROC/AP, and the separate P2 benchmark. Point out the independent PK-DDIP S0 AUROC 0.494. |
| Optional, 60–90 s | Analyze `atorvastatin` + `montelukast`, then press **Explore possible mechanisms**. Repeat with `bortezomib` + `alprazolam`. | DDInter records both pairs with severity and mechanism `Unknown`, and the baseline says nothing mechanistic because a record suppresses P1. The first pair still abstains — montelukast is outside the model's domain at 0.2571 against a 0.30 floor — and names the one premise each rule lacked. The second produces a tier-3 CYP3A candidate. This is the clearest demonstration of the project's central distinction: a recorded interaction with an unknown mechanism is not an explained one, and a hypothesis is not evidence. |
| 5:30–6:20 | Open **Architecture & subsystems**. Show the flow diagram, then expand **P2 · Direct pairwise model** and **CYP3A substrate / turnover predictor**. | Twenty-three subsystems, each with its status and measured scope. P2 reaches 0.748 controlled AUROC where the graph-degree control reaches 0.795, and 0.494 on the independent panel. The substrate model lost to a descriptor baseline and was never released. This is the honest answer to "how much of the reported performance survives controls?" |
| Optional | Enter `ketoconazole` and `maribavir` to show the frozen human PK reference. Or click **Replay the FDA example** under Research evaluation. | The first shows a measured study with a missed effect. The second uses the original replay to add a retrieved seladelpar substrate premise while preserving the baseline. Both carry their evidence limitations. |

If P2 is unavailable, use the documented, P1 and filtered drug-group examples. If the optional research worktree cannot load, use the original frozen P2 comparison and gate audit under **Research evaluation**. Keep the [user guide](LOCAL_DDI_USER_GUIDE.md) available for startup and troubleshooting, and use the [system audit](COMPLETE_DDI_SYSTEM_AUDIT.md) to explain the differences among property, pair-label and clinical evidence.
