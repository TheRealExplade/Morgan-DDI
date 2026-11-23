# Public DDI deployment

The unified dashboard exists at `research/unified-ddi-dashboard`, commit `3e1985a`. It accepts user-entered names and calls the original P1/R2 CLI bridge, drug-group `Study.demo` in both modes, and direct-P2 `Scorer.check`. The deployment worktree branches from that commit and keeps the same interface and model files.

**Public HTTPS URL is pending Render authorization.** The allowlisted release has a dedicated private GitHub repository. The service will operate independently of the laptop after deployment. [Private release repository](https://github.com/TheRealExplade/unified-ddi-render)

## Hosting

Render Free is the target for the public data profile. A free web instance has **512 MB RAM and 0.1 CPU**, sleeps after **15 minutes** without inbound traffic and typically takes **about one minute** to wake. The workspace receives **750 free instance hours per calendar month**. A Hobby workspace includes **5 GB outbound bandwidth and 500 standard build minutes per month**. The standard build instance has 2 CPUs and 8 GB RAM, with a 16 GB build disk limit and a 120-minute build timeout. Render documents an ephemeral runtime filesystem and no attachable persistent disks on Free. The application uses a read-only SQLite file baked into the Docker image. [Compute](https://render.com/docs/compute-plans) · [Free tier](https://render.com/docs/free) · [Build pipeline](https://render.com/docs/build-pipeline) · [Bandwidth](https://render.com/docs/outbound-bandwidth)

Render supports a private GitHub source repository through its Git provider integration and assigns an HTTPS web-service URL. Signup and the Free instance require no payment. Leaving the payment method unset makes quota exhaustion suspend the relevant service or builds instead of incurring overage charges. Service-initiated network traffic is subject to a separate free-tier restriction. The offline runtime makes no such calls. [First deploy](https://render.com/docs/your-first-deploy) · [Private Git connection](https://render.com/docs/git-provider) · [Render FAQ](https://render.com/docs/faq)

Hugging Face Spaces lists CPU Basic at 2 vCPU, 16 GB RAM and 50 GB ephemeral disk. A new Docker or Gradio Space requires a paid account plan, subject to a personal-account exception for qualifying ZeroGPU use. This Docker app does CPU-only inference. Static Spaces cannot run the Python inference service. [Spaces account and hardware policy](https://huggingface.co/docs/hub/spaces-overview)

OCI Always Free is a possible higher-memory alternative if free home-region capacity is available. Its Ampere allowance is equivalent to 2 OCPUs and 12 GB. It normally requires card verification, an ARM wheel lock, and separate HTTPS setup and testing. It would still require data-release permission for the full profile. No OCI account was provisioned. [OCI Always Free limits](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm) · [OCI account requirements](https://www.oracle.com/cloud/free/faq/)

## Architecture and availability

```text
Render HTTPS → one Gunicorn sync worker → existing Flask dashboard
  → read-only SQLite identity and FDA property snapshot
  → original RDKit features, P1 model, R2 and X1, drug groups and evidence gate
  → frozen aggregate evaluation and explicit unavailable subsystems
```

| Capability | Public package | Full localhost dashboard |
| --- | --- | --- |
| Identity and structure | Offline canonical RxNorm/PubChem lookup, 1,908 verified identities. Missing names are reported as unresolved. | Original SQLite identities and alias coverage, plus the local replay cache |
| Molecular features | Live RDKit Morgan/ECFP4 with the original parameters. No precomputed features in the export. | Cached or computed through the same functions |
| P1 CYP3A4 | Live frozen Random Forest with its original threshold and applicability rules | Live |
| FDA properties and R2/X1 | FDA property retrieval, directional rules, evidence and tiering | FDA and local Stockley-derived property scope |
| Six drug groups and v1.1 filtering | Live classifier, ChEMBL assay references, FDA anchors, accepted and withheld candidates, conflicts and abstentions | Live |
| DDInter documented pairs | Unavailable. Pairs carry a coverage status of `unavailable`. | Live lookup against original store |
| Direct experimental P2 | Frozen aggregate evaluation only. Live scoring is explicitly unavailable. | Live original XGBoost scores, threshold, domain and abstention |
| CYP3A substrate experiment | Evaluation only | Evaluation only in this dashboard |

All packaged inference runs offline. It accepts 2–6 names and enumerates pairs from distinct verified identities. Mixtures and alias lookups outside the exported canonical registry are outside the public snapshot's scope. The original D1 registry can use RxNorm/RxNav and PubChem in workflows with networking enabled, while the supported public and localhost commands below use the offline paths. Outbound citation links open in the visitor's browser.

## Data and licensing

- The immutable source SQLite file is **165,847,040 bytes (158.16 MiB)**. Its 11 tables include 2,297 drug rows, 2,276 aliases, 3,042 fingerprints, 655 property claims and 258,946 stored DDInter documented pairs. SHA-256 is `200e6327d327b5a9760332630b0a9a12dc06cc955388d81dc2ea3f6f014f6e24`.
- The exporter opens the source SQLite with `mode=ro` and writes a separate **1,363,968-byte** database. It includes 1,908 canonical identities and 424 FDA claims. It copies chemical facts with RxNorm and PubChem provenance, regenerates the canonical-name index and retains aggregate research metrics. Its pair tables and fingerprint table are empty by design. It omits the full HTTP cache, raw datasets, original SQLite snapshots, all Stockley-derived claim rows and all DDInter pair rows. The export contains only the two property-model joblib files and their required supporting references and policies. [FDA website policy](https://www.fda.gov/about-fda/about-website/website-policies) · [RxNorm API](https://lhncbc.nlm.nih.gov/RxNav/APIs/RxNormAPIs.html) · [PubChem source reuse](https://pubchem.ncbi.nlm.nih.gov/docs/data-sources)
- DDInter makes its data available under **CC BY-NC-SA 4.0**. The repository deliberately keeps DDInter downloads and the derived store local. P2 computes its cutoffs and domains using the frozen DDInter-dependent inputs. Shipping only its booster would leave its scoring contract incomplete. The prepared public release excludes the P2 model, split and validation data and includes only aggregate evaluation. A full public-data profile requires resolving the project's redistribution decision, satisfying DDInter attribution and share-alike for the intended derived materials, and revalidating capacity and parity. [DDInter terms](https://ddinter2.scbdd.com/terms/) · [CC BY-NC-SA](https://creativecommons.org/licenses/by-nc-sa/4.0/)
- Stockley's is a licensed product. The export omits source text, extracts and Stockley-sourced claim triples. Original rule templates can cite the literature. FDA evidence is a set of derived facts from FDA-authored tables and links to relevant label sections. Private manufacturers' label text is excluded. [Stockley's publisher](https://www.pharmaceuticalpress.com/content/stockleys-drug-interactions/) · [FDA drug interaction tables](https://www.fda.gov/drugs/development-resources/drug-interactions-labeling)
- ChEMBL is **CC BY-SA 3.0**. P1 and the group model retain the original reference fingerprints and metadata embedded in their inference artifacts. The release credits ChEMBL, includes the applicable licence reference, and excludes activity extracts and per-example split or prediction files. [ChEMBL](https://www.ebi.ac.uk/chembldb/) · [Release attribution](../deployment/ATTRIBUTION.md)

## Deployment procedure

Run in PowerShell from the isolated deployment worktree. The clean export is staged in `.cache\render-release`. Recreate it if absent. The exporter requires a new output directory and validates the source database and both model hashes. Use the exported directory as the Docker context and as the root of the standalone deployment repository.

```powershell
Set-Location 'C:\Users\amand\Desktop\CollegeStuff\Capstone\Morgan\.cache\unified-ddi-deployment'
if (-not (Test-Path .cache\render-release)) {
    python -B -m deployment.export_public --source-db ..\..\data\ddi.sqlite --output .cache\render-release
}
docker build --platform linux/amd64 -t unified-ddi-public:local .cache\render-release
docker run --rm --name unified-ddi-local --memory=512m --memory-swap=512m --cpus=0.1 --read-only --tmpfs /tmp:rw,nosuid,nodev,size=16m -e PORT=10000 -p 127.0.0.1:5057:10000 unified-ddi-public:local
```

In a second PowerShell window from the same worktree, run `python -B -m deployment.smoke http://127.0.0.1:5057`. For a full localhost demo, use the original dashboard command in the [demo guide](PUBLIC_DDI_DEMO_GUIDE.md).

1. Sign in to Render, keep the workspace on **Hobby**, and leave payment information unset. Authorize the Render GitHub integration for the private release repo `TheRealExplade/unified-ddi-render`. The release is already prepared with its own Git history. [Render access setup](https://render.com/docs/git-provider)
2. Use **New → Blueprint**, select that repository and branch `main`, and use `render.yaml`. Verify that the preview contains one **Free** web service before applying. [Render dashboard](https://dashboard.render.com/)
3. For a manual Web Service, use `unified-ddi-research` for the name, `main` for the branch, **Docker** for the runtime, the repo root as the Root Directory, `./Dockerfile` for the Dockerfile, and `.` for the context. Set the instance to **Free**, the health check to `/api/health`, and auto-deploy to off. The Docker command uses Render's `PORT`. Leave the override command and environment variables empty.
4. Once Render reports the service live, copy the assigned HTTPS URL and open it from another device. From the deployment worktree run `python -B -m deployment.smoke <actual-https-url>`. This checks live scores, rules, gates, model availability, input handling and protected-file routing.
5. Check the Render build and startup logs, the memory graph during analysis, and a first request following an idle spin-down. Repeat the smoke test after a restart once the health endpoint responds. Test browser tabs and drug entry separately. Hosted results remain pending until these checks run against the assigned URL.

## Security and operations

- Flask runs without debug or a debugger. Gunicorn binds the platform port, uses one synchronous worker, limits request headers and recycles a silent worker after 45 seconds. The browser gives up after 55 seconds and offers a retry message. Model libraries are limited to one numerical thread.
- The public request accepts JSON, enforces 4,096 bytes, up to six drug names and at most 100 characters per name, rejects control characters and applies a 30-analysis/minute service-wide in-memory limit. One worker handles one request at a time. Health checks are excluded from that limit. Render's 5-second health probe can queue behind active inference. [Health checks](https://render.com/docs/health-checks)
- The app uses read-only SQLite connections, a non-root container user, fixed local paths and no upload or command endpoint. Only the dashboard assets are served. There is no open CORS or user-controlled network fetch. The app sets CSP, frame, content-type, referrer and API cache headers. User-facing failure responses omit paths and stack traces. Gunicorn access logging is off and the app does not persist requests.
- Missing required artifacts or an incompatible P1 serialization prevent ready startup. A failed optional group model is reported as unavailable and other routes continue. Evidence scope differences can change retrieval and downstream routing, including whether P1 is assessed for a pair.

## Local validation and limits

The **Linux amd64 public image passed** on Docker at 0.1 CPU and 512 MiB RAM with swap disabled and the container filesystem read-only. Peak memory for the complete container was **387,772,416 bytes (369.8 MiB)**, with zero cgroup limit failures or OOM kills. The first analysis took **9.80 seconds** as the group artifacts loaded. Warm pair requests took **0.39–0.80 seconds**, the four-drug request took **0.92 seconds**, and the six-drug request produced **15 unique pairs in 1.78 seconds**. Timings are local measurements. A request made before the worker was ready during a local restart disconnected. The smoke suite passed after the health endpoint became available.

The clean release occupies **15,199,676 bytes (14.50 MiB)**, including **12,285,099 bytes** of model files. The image's compressed content is **208,575,962 bytes (198.9 MiB)**, with 855 MB of local Docker disk usage as reported by Docker Desktop. Its Linux CPython 3.12 wheels are hash-locked. Model dependencies include RDKit 2026.09.2, scikit-learn 1.6.1, NumPy 1.26.4, SciPy 1.15.2 and joblib 1.4.2. The CPU XGBoost library is an inherited import dependency. The public image contains no P2 model artifacts or split rows. The local Docker builder encountered a TLS trust error. A wheelhouse populated through the host's trusted connection supplied the same hash-checked wheels during validation. The staged release excludes the wheelhouse and Render's build uses the public package index.

The **full profile exceeded 512 MiB**. Docker recorded OOM termination with exit code 137 while the frozen P2 inputs loaded. At 1 CPU and 1,024 MiB the same six-pair analysis succeeded after **25.76 seconds**, with process peak RSS **1,014,288 KiB (990.5 MiB)**. The original store and research files were mounted read-only and the container had no network. Full-profile results rule out this implementation on Render Free even if data-release constraints are resolved.

| Verification | Result |
| --- | --- |
| Inherited unified parity, API and UI contract suite | 74 passed, covering the original CLI, P1, both group modes, P2 and fingerprint bits. |
| Production HTTP and Chromium | Health and homepage, manually adding and removing drug names, all result tabs, live inference, invalid inputs, blocked artifact routes, and multi-drug checks passed. The smoke suite passed again after restart. |
| Public versus original parity | Econazole P1 `0.9608704787477416` with threshold `0.6443414492336824` and R-007. Meclizine hERG `0.8102675135189906` with an eligible gate verdict. SERT was withheld and DG-002 remained. The withheld and abstention presets and six-pair result matched their expected decisions. |
| Full Linux P2 parity | Econazole and triazolam scored `0.16970387243735766` against `0.25557011795543905`, matching the standalone fixture. The public profile explicitly omits this score. |
| Reduced evidence scope | Itraconazole and midazolam has a documented DDInter record on the full dashboard. Its FDA-backed mechanism remains on the public profile. P1 applicability can be evaluated differently when DDInter is absent because the original pipeline gives documented records priority. |
| Runtime failures and immutability | Confirmed that a missing DB creates no file, SQLite rejects writes, missing optional group data leaves P1 working, rate limiting returns 429, and no open CORS header is set. Verified all 369 frozen baseline entries, 12 P2 follow-up hashes, 66 original P1 baseline hashes and 8 original viewer hashes. The production DB's SHA-256 matches the original manifest. |
| Hosted | Pending deployment. No Render cold start, HTTP round trip, cloud memory graph, hosted replay, or hosted restart was observed. |

The research dashboard can run fully on localhost using the original database and models. A temporary Cloudflare Quick Tunnel can expose the **allowlisted public profile** for a live demonstration. It relies on the laptop and the running tunnel process. Use the fallback commands in the demo guide. [Cloudflare Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)
