#!/usr/bin/env python3
"""
scrape_mutations.py

NEI does not export deterministic mutations cleanly. They are hardcoded in
CropsNH's MutationLoader.java. This script fetches that file (or reads a
local copy) and writes a CSV for build_graph.py:

    output,parent1,parent2,parent3,parent4,conditions...

Crop names are Java field names (e.g. Wheat, BonsaiOak), not display names.
build_graph.py resolves them against the crop registry.

    python3 scripts/scrape_mutations.py --out data/deterministicMutations_scraped.csv
    python3 scripts/scrape_mutations.py --source path/to/MutationLoader.java --out ...
"""

from __future__ import annotations

import argparse
import csv
import re
import urllib.request
from pathlib import Path
from typing import List, Optional

RAW_URL = (
    "https://raw.githubusercontent.com/GTNewHorizons/CropsNH/master/"
    "src/main/java/com/gtnewhorizon/cropsnh/loaders/MutationLoader.java"
)

NEW_MUTATION_RE = re.compile(r"new\s+CropMutation\s*\(")
REGION_RE = re.compile(r"//\s*region\s+(.*)")
ENDREGION_RE = re.compile(r"//\s*endregion")
MODLOADED_RE = re.compile(r"ModUtils\.(\w+)\.isModLoaded\(\)")


def fetch_source(url: str) -> str:
    with urllib.request.urlopen(url) as resp:  # nosec - fixed, known GitHub raw URL
        return resp.read().decode("utf-8")


def find_matching_paren(text: str, open_idx: int) -> int:
    """open_idx points at a '('. Returns the index of its matching ')'."""
    depth = 1
    i = open_idx + 1
    while i < len(text):
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise ValueError(f"Unbalanced parens starting at {open_idx}")


def find_statement_end(text: str, start_idx: int) -> int:
    """start_idx is right after the constructor's closing ')'. Scans forward
    through any chained `.method(...)` calls to the ';' that ends the whole
    statement (the one at paren depth 0)."""
    depth = 0
    i = start_idx
    while i < len(text):
        c = text[i]
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
        elif c == ";" and depth == 0:
            return i
        i += 1
    raise ValueError(f"Unterminated statement starting at {start_idx}")


def extract_chain_features(chain_text: str) -> tuple[bool, List[str]]:
    """Given the text between a CropMutation(...) constructor and its
    terminating ';', returns (machine_only, [raw requirement expressions])."""
    machine_only = ".machineOnly()" in chain_text
    requirements: List[str] = []
    for m in re.finditer(r"\.addRequirement\s*\(", chain_text):
        open_idx = chain_text.index("(", m.start())
        close_idx = find_matching_paren(chain_text, open_idx)
        requirements.append(chain_text[open_idx + 1 : close_idx].strip())
    return machine_only, requirements


def find_active_mods(text: str, statement_idx: int) -> List[str]:
    """Walk backward to find ModUtils.*.isModLoaded() guards wrapping this statement."""
    depth = 0
    mods: List[str] = []
    i = statement_idx - 1
    while i >= 0:
        c = text[i]
        if c == "}":
            depth += 1
        elif c == "{":
            if depth == 0:
                # brace opens the block containing our statement
                line_start = text.rfind("\n", 0, i) + 1
                line = text[line_start:i]
                found = MODLOADED_RE.findall(line)
                mods.extend(found)
            else:
                depth -= 1
        i -= 1
    mods.reverse()
    return mods


def current_region(text: str, idx: int) -> Optional[str]:
    """Nearest preceding // region comment before idx."""
    region = None
    for m in re.finditer(r"//\s*(region|endregion)\b(.*)", text[:idx]):
        if m.group(1) == "region":
            region = m.group(2).strip()
        else:
            region = None
    return region


def parse_mutations(java_src: str) -> List[dict]:
    mutations = []
    for m in NEW_MUTATION_RE.finditer(java_src):
        open_paren = java_src.index("(", m.start())
        close_paren = find_matching_paren(java_src, open_paren)
        args_text = java_src[open_paren + 1 : close_paren]
        args = [a.strip() for a in args_text.split(",") if a.strip()]
        if len(args) < 3:  # output + at least 2 parents
            continue
        output, parents = args[0], args[1:]

        stmt_end = find_statement_end(java_src, close_paren + 1)
        chain_text = java_src[close_paren + 1 : stmt_end]
        machine_only, requirements = extract_chain_features(chain_text)

        mods = find_active_mods(java_src, m.start())
        region = current_region(java_src, m.start())

        conditions = list(requirements)
        if machine_only:
            conditions.append("Breeding machine only")
        if mods:
            conditions.append("Requires mod(s): " + ", ".join(sorted(set(mods))))

        mutations.append(
            {
                "output": output,
                "parents": parents,
                "conditions": conditions,
                "region": region,
            }
        )
    return mutations


def write_csv(mutations: List[dict], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["output", "parent1", "parent2", "parent3", "parent4", "conditions"])
        for mut in mutations:
            parents = mut["parents"][:4] + [""] * (4 - len(mut["parents"]))
            writer.writerow([mut["output"], *parents, *mut["conditions"]])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        default=None,
        help="Local path to MutationLoader.java. If omitted, fetches from GitHub.",
    )
    parser.add_argument(
        "--out", type=Path, default=Path("data/deterministicMutations_scraped.csv")
    )
    args = parser.parse_args()

    if args.source:
        java_src = args.source.read_text(encoding="utf-8")
    else:
        print(f"Fetching {RAW_URL} ...")
        java_src = fetch_source(RAW_URL)

    mutations = parse_mutations(java_src)
    write_csv(mutations, args.out)

    by_region: dict[str, int] = {}
    for mut in mutations:
        by_region[mut["region"] or "(none)"] = by_region.get(mut["region"] or "(none)", 0) + 1

    print(f"Wrote {args.out} -- {len(mutations)} deterministic mutations.")
    print("By region:")
    for region, count in sorted(by_region.items(), key=lambda kv: -kv[1]):
        print(f"   {region}: {count}")


if __name__ == "__main__":
    main()
