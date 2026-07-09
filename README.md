# CropsNH breeding paths

Graph for **CropsNH** breeding in GTNH. Pick a target, list what you have,
get a shortest path.

`web/index.html` ships with sample data. Run `build_graph.py` and commit
`web/graph.json` to replace it with real pack data.

Unofficial fan tool. Not affiliated with GTNH or the CropsNH mod.

## Get the data

Two sources. NEI dumps crops and pools; deterministic mutations come from the
CropsNH Java source (NEI does not export them cleanly).

### Crops and mutation pools (NEI)

1. Load a GTNH world (single- or multiplayer; dumps save on your client).
2. Press `E`, open NEI.
3. Wrench icon, lower-left.
4. **Tools → Data Dumps**.
5. Under **Crops NH**, dump **Crops** and **Mutation Pools**. Skip
   Deterministic Mutations and anything else you do not need.

Files land in `dumps/` under your instance folder (launcher **Open Folder** if
you are not sure where that is). Names are fixed: `cropRegistry.csv`,
`mutationPools.csv`.

Dump after the world has loaded so addon crops are registered.

### Deterministic mutations (scrape from Java)

No game needed. `scripts/scrape_mutations.py` pulls `MutationLoader.java`
from GitHub and parses the `CropMutation(...)` calls:

```sh
python3 scripts/scrape_mutations.py --out data/deterministicMutations_scraped.csv
```

Writes mod gates, machine-only flags, and requirement text into `conditions`
when the source has them.

If GitHub is blocked, download `MutationLoader.java` locally and pass
`--source`.

## Data version

Edit **`data/DATA_VERSION`** (one line) before rebuilding, e.g.:

```text
GTNH 2.9 / CropsNH (NEI dump 2026-06)
```

`build_graph.py` copies that into `graph.json` as `meta.dataVersion`, plus
`meta.generatedAt` (UTC date). The site footer shows both.

When the pack updates:

1. Edit `data/DATA_VERSION`.
2. Refresh dumps and re-run the scraper if needed.
3. Rebuild `web/graph.json` and commit.

## Build graph.json

Python 3, stdlib only:

```sh
python3 scripts/build_graph.py \
  --crops path/to/cropRegistry.csv \
  --mutations data/deterministicMutations_scraped.csv \
  --pools path/to/mutationPools.csv \
  --out web/graph.json
```

No arguments uses `data/sample/`:

```sh
python3 scripts/build_graph.py
```

Unmatched crop names become stub nodes (`unresolved:...`) and a warning in
the build output. Add a row to `data/crop_aliases.csv` (`alias,crop_id`) to
fix them.

## Publish on GitHub Pages

1. Push to a public GitHub repo.
2. **Settings → Pages → Deploy from a branch.**
3. Branch `main` (or `master`), folder **`/web`**.
4. Commit **`web/graph.json`**. There is no build step on GitHub.
5. Site URL: `https://<user>.github.io/<repo>/`.

To update: change `DATA_VERSION`, rebuild, commit, push.

## Run locally

Do not open `index.html` as a file. Browsers block `fetch('graph.json')`.

```sh
cd web
python3 -m http.server 8000
# http://localhost:8000
```

## Graph

- Green crop, gold target, green border = in your list.
- Diamond = stick recipe. Dashed diamond = breeding machine. Oval = pool (1/N).
- Red dashed border = crop missing from registry dump.

## Limitations

- Pool weights not in NEI dump; odds are 1/N only.
- `unresolved:` stubs = name mismatch (see build warnings).
- First visit loads wheat, potato, carrot, rice, soybean as a **demo** so the
  graph is not empty. Not your inventory. Clear and add yours.
- Set `SITE_REPO` in `index.html` to your GitHub repo URL (e.g.
  `https://github.com/you/cropsnh_maps`) for the footer issue link.
