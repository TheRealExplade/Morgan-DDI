# Drug fixtures (D1 output)

Real `Drug` records produced by the registry from the committed HTTP cache.
Build against these; do not hand-edit them. Regenerate with
`DDI_REGEN_FIXTURES=1 python -m pytest tests/test_registry.py`. A test fails if
they drift from what D1 produces, and another checks that every key in
`ingredients` / `candidates` has its own `drug.ref.*.json`.

| File | Input | What it shows |
|---|---|---|
| `drug.verified.json` | atorvastatin | The normal case. `drug_key = dk_<inchikey>` |
| `drug.verified-standardized.json` | valproic acid | `smiles_raw` is PubChem's anion; `smiles_std` is the neutral parent the key comes from |
| `drug.verified-no-structure.json` | levo-methamphetamine | Identity verified, no structure: `dk_rx_<rxcui>`, `modality: unknown`. **Not an error** |
| `drug.stereo-racemate.json` / `drug.stereo-enantiomer.json` | omeprazole / esomeprazole | Different `drug_key`, same `inchikey_skeleton` |
| `drug.mixture.json` | Percocet | `ingredients` lists each constituent's drug_key |
| `drug.mixture-historical.json` | Vicodin | Obsolete brand. Ingredients came from `RxNav:historystatus` (see provenance) and describe a historical formulation |
| `drug.biologic.json` | adalimumab | `structure_status: not_applicable` |
| `drug.ambiguous.json` | levo | `candidates` lists the rivals D1 refused to choose between |
| `drug.unresolved.json` | metho | A fragment. RxNav offered nothing resolvable |
| `drug.unresolved-no-match.json` | notadrugxyz | No match at all |
| `drug.ref.*.json` | — | Drugs that the above point at through `ingredients` / `candidates` |

## Rendering rules for X2

- **`unresolved` is never "not found".** It means D1 could not identify the
  name — often a fragment or misspelling (`metho`) — not that the drug does not
  exist. Render it as a prompt to be more specific ("Could not identify 'metho'.
  Please give the full drug name."). The reason is in the last
  `D1:decision:` entry of `provenance`. A `dk_unresolved_` key never enters an
  analysed pair (invariant 5): the pipeline stops and asks.
- **`candidates` are "names we couldn't separate", not "drugs you might
  mean".** They are the concepts RxNav could not rank apart, not a clinical
  differential. For `levo` they are levothyroxine, L-ornithine and
  levo-methamphetamine; levofloxacin and levetiracetam are absent because RxNav
  never returned them.
- **`RxNav:historystatus` provenance must be shown.** An obsolete brand's
  ingredient list is historical; a product reformulated before retirement may
  no longer be dispensed in that form.
