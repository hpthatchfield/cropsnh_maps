# CropsNH breeding paths

Graph routes to get **CropsNH** seeds in GTNH. Pick a target, list what you have, get a path that doesn't drive you completely insane (at least not more than is necessary).

The current version of `web/index.html` was built with old NEI data (for now, hopefully I can fix this soon). Run `build_graph.py` and replace `web/graph.json` to update it with new pack data.

This is a completely unofficial tool I built for fun and practice. Neither I nor my code are affiliated with GTNH or the CropsNH mod.

## Get the data

Currently, you have to grab data from of two sources if you want to get the current version. NEI dumps crops and pools and deterministic mutations come from the CropsNH Java source (NEI does not export them cleanly, some kinda bug I think?).

### Crops and mutation pools (NEI)

1. Load a GTNH world (single or multiplayer, data dumps will save on your local client).
2. Press `E`, open NEI.
3. Wrench icon, lower left.
4. **Tools → Data Dumps**.
5. Under **Crops NH**, dump **Crops** and **Mutation Pools**.

Files land in `dumps/` under your instance folder (launcher **Open Folder** if you are not sure where that is). Names are fixed: `cropRegistry.csv`,`mutationPools.csv`.

### Deterministic mutations (scrape from Java)

`scripts/scrape_mutations.py` pulls `MutationLoader.java` from GitHub and parses the `CropMutation(...)` calls:

```sh
python3 scripts/scrape_mutations.py --out data/deterministicMutations_scraped.csv
```

Writes mod gates, machine-only warnings, and requirement text into `conditions` when the source has them.

You can also download `MutationLoader.java` locally and pass `--source`.

## Data version

Edit **`data/DATA_VERSION`** (one line) before rebuilding, like

```text
GTNH 2.9 / CropsNH (NEI dump 2026-06)
```

`build_graph.py` copies that into `graph.json` as `meta.dataVersion`, plus `meta.generatedAt` (UTC date). The site footer shows both.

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

No arguments use `data/sample/`:

```sh
python3 scripts/build_graph.py
```

Unmatched crop names become stub nodes (`unresolved:...`) and a warning in the build output. Add a row to `data/crop_aliases.csv` (`alias,crop_id`) to fix them if you need to for some reason.

## Run locally

Do not open `index.html` as a file. Browsers block `fetch('graph.json')`.

```sh
cd web
python3 -m http.server 8000
# http://localhost:8000
```

## Limitations

- Pool weights not in NEI dump; odds are 1/N only.
- `unresolved:` stubs = name mismatch (see build warnings).
- First visit loads wheat, potato, carrot, rice, soybean as a **initial sample** so the
  graph is not empty when it opens (ie so it doesn't look dumb). You should clear those and add whatever seeds you have 31/31/31'd (or not if you aren't a perfectionist, live your best life).
