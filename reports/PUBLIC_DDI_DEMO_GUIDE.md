# Unified DDI public demo guide

The public HTTPS address will appear in Render after deployment. The public-profile container can also be served at **http://127.0.0.1:5057** using the commands in the [deployment report](PUBLIC_DDI_DEPLOYMENT.md). The first page load after 15 minutes of inactivity can take about one minute on Render Free. [Render idle and wake behavior](https://render.com/docs/free)

## Run an analysis

1. Enter a canonical drug name and press **Enter** or **Add**. Add 2–6 names. Remove a name with the **×** button next to it.
2. Click **Analyze** and wait for the overview. The loaded preset buttons fill the input list and still run live inference. An unresolved name is reported separately. Pairing uses the distinct verified drug identities.
3. Open **Molecular processing** for resolved names, source references, SMILES, RDKit Morgan bit indices and descriptors.
4. Open **Model inference** for P1 and the six group labels. Inspect applicability, the frozen reporting threshold, assay references and any gate decisions. Some molecules abstain before any group scores can be emitted.
5. Open **Pairwise findings** to inspect FDA-backed R2 rules, filtered group hypotheses and withheld candidates. Switch to **Pipeline trace** to follow one pair step by step. **Evidence & conflicts** lists provenance, contradictions and what blocked a conclusion.
6. Open **Research evaluation** for frozen P1 and group property-model metrics and direct P2's benchmark summary. The public release marks DDInter pair retrieval and live P2 as unavailable.

## Example inputs

| Input | What to inspect |
| --- | --- |
| Econazole, triazolam | P1 accepts the econazole CYP3A4 premise at 0.96087 against 0.64434. FDA substrate evidence and rule R-007 support a tier-3 mechanism. |
| Ondansetron, meclizine | DG-002 survives the gate. Meclizine's hERG class score is 0.81027 and its predicted SERT premise is excluded from candidate generation. |
| Imipramine, apixaban | The unfiltered mode proposes DG-004. The gate withholds the predicted SERT premise. |
| Caffeine, apixaban | Group scoring withholds caffeine as a development identity. The pair is shown with insufficient evidence. |
| Fluoxetine, imipramine, apixaban, caffeine | Four identities produce six unique pairs. |
| Itraconazole, midazolam | Local full dashboard example. DDInter records the pair alongside an FDA-premise R2 mechanism. The public profile can show the FDA mechanism and marks the DDInter route unavailable. |

The examples above are validated against the local deployment or the full localhost dashboard as indicated. Hosted verification is pending.

## Interpret the evidence

P1's AUROC and AUPRC describe single-molecule CYP3A4 assay classification on a scaffold-held-out test. The group metrics describe single-molecule laboratory class membership. Direct P2 was evaluated on recorded DDInter labels on a frozen benchmark, and its independent exposure evaluation generalised weakly. There is no independently established clinical pair-level accuracy for these predictions or rules. Use the outputs for research discussion only. A withheld, unavailable or unresolved result carries the displayed reason and must not be interpreted as a finding about the pair.

## Local fallback

Run the full research dashboard on the laptop using the existing validated Python 3.12 environment. Paths below are relative to the deployment worktree.

```powershell
Set-Location 'C:\Users\amand\Desktop\CollegeStuff\Capstone\Morgan\.cache\unified-ddi-deployment'
$env:DDI_UNIFIED_DB = (Resolve-Path ..\..\data\ddi.sqlite).Path
$env:DDI_UNIFIED_CACHE = (Resolve-Path ..\http).Path
$env:DDI_UNIFIED_OFFLINE = '1'
$env:DDI_UNIFIED_PORT = '5055'
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
python -B -m webapp.app
```

Open **http://127.0.0.1:5055/**. The first pair can take longer while P2 loads its frozen benchmark. Keep this full-data dashboard on localhost. To share a temporary demo URL during a hosting outage, start the allowlisted public container on port 5057, then run `cloudflared tunnel --url http://localhost:5057`. Share the HTTPS URL printed by the command. The laptop and tunnel must stay running. [Cloudflare Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)

If a hosted analysis gives a busy or timeout message, wait for the service to wake and retry with two canonical names. If the error persists, run the localhost demo. An unresolved result indicates the name was unavailable in the selected offline registry. Try the canonical ingredient name or the demo preset.
