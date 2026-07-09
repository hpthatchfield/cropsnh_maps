#!/usr/bin/env python3
"""
build_graph.py

NEI CSV exports -> web/graph.json for the static viewer.

Inputs: crop registry, deterministic mutations, mutation pools.

    python3 scripts/build_graph.py \\
        --crops data/dumps/cropRegistry.csv \\
        --mutations data/deterministicMutations_scraped.csv \\
        --pools data/dumps/mutationPools.csv \\
        --out web/graph.json
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Set


def normalize_name(name: str) -> str:
    return re.sub(r"\s+", " ", name or "").strip().lower()


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", (name or "").lower()).strip("_")
    return slug or "unnamed"


def local_id(crop_id: str) -> str:
    return crop_id.split(":", 1)[-1] if ":" in crop_id else crop_id


def java_field_name(local: str) -> str:
    if not local:
        return ""
    return local[0].upper() + local[1:]


def register_lookup(name_lookup: Dict[str, str], alias: str, crop_id: str) -> None:
    key = normalize_name(alias)
    if key:
        name_lookup.setdefault(key, crop_id)


def humanize_local_id(local: str) -> str:
    """camelCase registry id -> display label."""
    if not local:
        return ""
    spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", local)
    spaced = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", spaced)
    spaced = spaced.replace("_", " ")
    return spaced.strip().title()


def looks_like_lang_key(name: str) -> bool:
    if not name:
        return True
    if name.startswith(("cropsnh_crops.", "tile.", "item.")):
        return True
    if "." in name and " " not in name:
        return True
    return False


def crop_display_name(crop_id: str, name: str, unlocalised: str) -> str:
    if name and not looks_like_lang_key(name):
        return name
    lid = local_id(crop_id)
    if lid:
        return humanize_local_id(lid)
    if unlocalised and "." in unlocalised:
        return humanize_local_id(unlocalised.rsplit(".", 1)[-1])
    return name or crop_id


def load_crops(path: Path):
    """Returns (crops_by_id, name_lookup)."""
    crops: Dict[str, dict] = {}
    name_lookup: Dict[str, str] = {}

    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            crop_id = (row.get("ID") or "").strip()
            name = (row.get("Name") or "").strip()
            unlocalised = (row.get("Unlocalised Name") or "").strip()
            if not crop_id:
                crop_id = slugify(name or unlocalised)

            tier_raw = (row.get("Tier") or "").strip()
            try:
                tier = int(tier_raw)
            except ValueError:
                tier = None

            crops[crop_id] = {
                "id": crop_id,
                "name": crop_display_name(crop_id, name, unlocalised),
                "unlocalisedName": unlocalised,
                "soilType": (row.get("Soil Type") or "").strip(),
                "tier": tier,
                "growthDuration": (row.get("Growth Duration") or "").strip(),
                "growthRequirements": (row.get("Growth Requirements") or "").strip(),
                "dropTable": (row.get("Drop Table") or "").strip(),
                "unresolved": False,
            }

            lid = local_id(crop_id)
            for alias in (crop_id, lid, java_field_name(lid), name, unlocalised):
                register_lookup(name_lookup, alias, crop_id)

    return crops, name_lookup


def load_aliases(path: Optional[Path], name_lookup: Dict[str, str]) -> None:
    """Optional alias -> crop_id overrides (data/crop_aliases.csv)."""
    if path is None or not path.is_file():
        return
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            alias = (row.get("alias") or row.get("Alias") or "").strip()
            crop_id = (row.get("crop_id") or row.get("Crop ID") or row.get("ID") or "").strip()
            if alias and crop_id:
                name_lookup[normalize_name(alias)] = crop_id


def resolve_crop(
    raw_name: str,
    crops: Dict[str, dict],
    name_lookup: Dict[str, str],
    unresolved: Set[str],
) -> Optional[str]:
    """Resolves a crop reference from mutation/pool/scraper CSVs to a registry id.
    If it's not in the crop registry dump (addon mod crop missed, or a
    localization mismatch), a stub node is created so the graph still
    renders, and the name is recorded as unresolved for the build summary."""
    raw_name = (raw_name or "").strip()
    if not raw_name:
        return None
    key = normalize_name(raw_name)
    if key in name_lookup:
        return name_lookup[key]

    stub_id = "unresolved:" + slugify(raw_name)
    if stub_id not in crops:
        crops[stub_id] = {
            "id": stub_id,
            "name": raw_name,
            "unlocalisedName": "",
            "soilType": "",
            "tier": None,
            "growthDuration": "",
            "growthRequirements": "",
            "dropTable": "",
            "unresolved": True,
        }
    unresolved.add(raw_name)
    return stub_id


def load_deterministic_mutations(
    path: Path,
    crops: Dict[str, dict],
    name_lookup: Dict[str, str],
    unresolved: Set[str],
) -> List[dict]:
    """The dump always pads parent columns to 4 (blank if unused), then
    appends 0+ condition columns after that -- so rows are ragged only
    at the tail, never in the parent columns."""
    recipes: List[dict] = []
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader, None)  # header
        for i, row in enumerate(reader):
            if not row or not row[0].strip():
                continue
            output_name = row[0]
            parent_names = row[1:5]
            conditions = [c.strip() for c in row[5:] if c and c.strip()]

            output_id = resolve_crop(output_name, crops, name_lookup, unresolved)
            parent_ids = [
                resolve_crop(p, crops, name_lookup, unresolved)
                for p in parent_names
                if p and p.strip()
            ]
            parent_ids = [p for p in parent_ids if p]

            if output_id is None or len(parent_ids) < 2:
                continue

            recipes.append(
                {
                    "id": f"det_{i}",
                    "type": "deterministic",
                    "output": output_id,
                    "parents": parent_ids,
                    "conditions": conditions,
                }
            )
    return recipes


def load_mutation_pools(
    path: Path,
    crops: Dict[str, dict],
    name_lookup: Dict[str, str],
    unresolved: Set[str],
) -> Dict[str, dict]:
    pools: Dict[str, dict] = {}
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if not header:
            return pools

        pool_names = header[1:]
        pool_ids = []
        for name in pool_names:
            pool_id = "pool_" + slugify(name)
            pools[pool_id] = {"id": pool_id, "name": name, "members": []}
            pool_ids.append(pool_id)

        for row in reader:
            if not row or not row[0].strip():
                continue
            crop_id = resolve_crop(row[0], crops, name_lookup, unresolved)
            if crop_id is None:
                continue
            for pool_id, flag in zip(pool_ids, row[1:]):
                if flag.strip().upper() == "TRUE":
                    pools[pool_id]["members"].append(crop_id)

    # pools with <2 members dropped (same as in-game)
    return {pid: p for pid, p in pools.items() if len(p["members"]) >= 2}


def load_data_version(path: Path) -> str:
    if not path.is_file():
        return "unknown"
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            return line
    return "unknown"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--crops", type=Path, default=Path("data/sample/crop_registry.csv"))
    parser.add_argument(
        "--mutations", type=Path, default=Path("data/sample/deterministic_mutations.csv")
    )
    parser.add_argument("--pools", type=Path, default=Path("data/sample/mutation_pools.csv"))
    parser.add_argument(
        "--aliases",
        type=Path,
        default=Path("data/crop_aliases.csv"),
        help="alias,crop_id CSV for names that fail to resolve (optional).",
    )
    parser.add_argument("--out", type=Path, default=Path("web/graph.json"))
    parser.add_argument(
        "--version-file",
        type=Path,
        default=Path("data/DATA_VERSION"),
        help="One-line pack label for graph.json meta (see data/DATA_VERSION).",
    )
    parser.add_argument(
        "--version",
        type=str,
        default=None,
        help="Override DATA_VERSION for this build only.",
    )
    args = parser.parse_args()

    unresolved: Set[str] = set()

    crops, name_lookup = load_crops(args.crops)
    load_aliases(args.aliases, name_lookup)
    recipes = load_deterministic_mutations(args.mutations, crops, name_lookup, unresolved)
    pools = load_mutation_pools(args.pools, crops, name_lookup, unresolved)

    meta = {
        "dataVersion": args.version or load_data_version(args.version_file),
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
    }
    graph = {
        "meta": meta,
        "crops": crops,
        "deterministicRecipes": recipes,
        "pools": pools,
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(graph, indent=2), encoding="utf-8")

    print(
        f"Wrote {args.out} -- {len(crops)} crops, "
        f"{len(recipes)} deterministic recipes, {len(pools)} pools "
        f"({meta['dataVersion']})."
    )
    if unresolved:
        print(
            f"\nWARNING: {len(unresolved)} name(s) in mutations/pools not in crop registry:"
        )
        for name in sorted(unresolved):
            print(f"   - {name}")
        print(
            "Stub nodes added (id prefix unresolved:). Re-dump the registry after "
            "addons load, or add aliases in data/crop_aliases.csv."
        )


if __name__ == "__main__":
    main()
