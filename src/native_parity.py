"""Compare three native RECAST builds on the same prepared repository inputs."""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import math
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import common as C

FIELDS = ("source_users", "target_users", "edge_persistence", "topological_overlap", "classes")
PINS = {
    "release": "4fdd79b86ace71852f18eca18301351169f01d58",
    "feature_off": "1d72cb93ab01de2c60d2a08afe5097571b43fe60",
    "roaring": "1d72cb93ab01de2c60d2a08afe5097571b43fe60",
}
CONTACTS = ("all_contacts", "crowd_filtered")


def run_worker(source: Path, extension: Path, p_rnd: float, work: Path) -> dict:
    # Use the matching Python wrapper for each Rust revision.
    sys.path.insert(0, str(source.resolve()))
    spec = importlib.util.spec_from_file_location("fastmob._core", extension.resolve())
    if spec is None or spec.loader is None:
        raise RuntimeError(f"could not load {extension}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sys.modules["fastmob._core"] = module

    import numpy as np
    from fastmob.social import recast_from_staypoints

    os.environ["FASTMOB_RECAST_PROFILE"] = "1"
    C.WORK = work
    import fm

    result = recast_from_staypoints(
        fm.merged_staypoints(),
        fm.global_locations(),
        min_minutes_for_encounter=C.MIN_ENCOUNTER_MIN,
        p_rnd=p_rnd,
        random_replicates=C.REPLICAS,
        seed=C.SEED,
    )
    arrays = {name: getattr(result, name).to_numpy() for name in FIELDS}
    a, b = arrays["source_users"], arrays["target_users"]
    arrays["source_users"], arrays["target_users"] = np.minimum(a, b), np.maximum(a, b)
    order = np.lexsort((arrays["target_users"], arrays["source_users"]))
    return {
        "days": result.time_steps,
        "edges": len(a),
        "thresholds": [result.persistence_threshold, result.overlap_threshold],
        "class_counts": np.bincount(arrays["classes"], minlength=len(C.CLASS_NAMES)).tolist(),
        "digests": {name: hashlib.sha256(arrays[name][order].tobytes()).hexdigest() for name in FIELDS},
    }


def case(results: dict, rule: str, p_rnd: float) -> dict:
    reference = results["release"]
    for variant, current in results.items():
        for key, value in reference.items():
            if current[key] != value:
                raise RuntimeError(f"{rule} p_rnd={p_rnd}: {variant} differs in {key}")
    return {
        "contact_rule": rule,
        "p_rnd": p_rnd,
        "days": reference["days"],
        "edges": reference["edges"],
        "persistence_threshold": reference["thresholds"][0],
        "overlap_threshold": reference["thresholds"][1],
        "classes": dict(zip(C.CLASS_NAMES, reference["class_counts"], strict=True)),
        "exact_match": True,
    }


def validate_report(report: dict) -> None:
    """Validate the public comparison schema and reject individual-level fields."""
    expected = {"build_revisions", "seed", "random_replicates", "min_encounter_minutes", "cases"}
    if (
        set(report) != expected
        or report["build_revisions"] != PINS
        or report["seed"] != C.SEED
        or report["random_replicates"] != C.REPLICAS
        or report["min_encounter_minutes"] != C.MIN_ENCOUNTER_MIN
    ):
        raise ValueError("invalid native parity metadata")
    seen = set()
    for row in report["cases"]:
        if set(row) != {
            "contact_rule", "p_rnd", "days", "edges", "persistence_threshold",
            "overlap_threshold", "classes", "exact_match",
        }:
            raise ValueError("invalid native parity case fields")
        key = (row["contact_rule"], row["p_rnd"])
        if key in seen or key[0] not in CONTACTS or key[1] not in C.P_SENSITIVITY:
            raise ValueError("duplicate or unknown native parity case")
        seen.add(key)
        counts = row["classes"]
        if (
            row["exact_match"] is not True
            or row["days"] != 75 - len(C.EXCLUDED_DAYS)
            or set(counts) != set(C.CLASS_NAMES)
            or any(type(n) is not int or 0 < n < C.MIN_PAIRS or n < 0 for n in counts.values())
            or row["edges"] != sum(counts.values())
            or not all(0 <= row[name] <= 1 for name in ("persistence_threshold", "overlap_threshold"))
        ):
            raise ValueError("invalid native parity aggregates")
    if seen != {(rule, p) for rule in CONTACTS for p in C.P_SENSITIVITY}:
        raise ValueError("incomplete set of native parity cases")


def check_reference_tables(report: dict, results: Path) -> None:
    """Confirm the reference run agrees with the repository's sensitivity tables."""
    for rule, folder in zip(CONTACTS, (results, results / "robustness"), strict=True):
        with (folder / "recast_sensitivity.csv").open(newline="") as stream:
            expected = {(float(row["p_rnd"]), row["class"]): row for row in csv.DictReader(stream)}
        for row in report["cases"]:
            if row["contact_rule"] != rule:
                continue
            for label, count in row["classes"].items():
                published = expected[row["p_rnd"], label]
                if (
                    count != int(published["edges"])
                    or round(row["persistence_threshold"] * row["days"]) != int(published["persistence_threshold_days"])
                    or not math.isclose(row["overlap_threshold"], float(published["overlap_threshold"]), abs_tol=5.1e-9)
                ):
                    raise ValueError(f"{rule} p_rnd={row['p_rnd']} {label}: differs from the reference sensitivity table")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", nargs=2, type=Path, metavar=("SOURCE", "EXTENSION"))
    parser.add_argument("--feature-off", nargs=2, type=Path, metavar=("SOURCE", "EXTENSION"))
    parser.add_argument("--roaring", nargs=2, type=Path, metavar=("SOURCE", "EXTENSION"))
    parser.add_argument("--crowd-work", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--jobs", type=int, default=1, help="parallel builds per case")
    parser.add_argument("--worker", nargs=4, metavar=("SOURCE", "EXTENSION", "P_RND", "WORK"))
    args = parser.parse_args()
    if args.worker:
        source, extension, p_rnd, work = args.worker
        print(json.dumps(run_worker(Path(source), Path(extension), float(p_rnd), Path(work))))
        return

    builds = {name: getattr(args, name) for name in PINS}
    if not all(builds.values()) or args.crowd_work is None or args.output is None:
        parser.error("provide all three builds, --crowd-work, and --output")
    for name, (source, extension) in builds.items():
        revision = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
        if revision != PINS[name] or not extension.is_file():
            parser.error(f"{name} requires revision {PINS[name]} and a compiled extension")
    report = {
        "build_revisions": PINS,
        "seed": C.SEED,
        "random_replicates": C.REPLICAS,
        "min_encounter_minutes": C.MIN_ENCOUNTER_MIN,
        "cases": [],
    }
    def worker(build, work, p_rnd):
        name, (source, extension) = build
        completed = subprocess.run(
            [sys.executable, __file__, "--worker", str(source), str(extension), str(p_rnd), str(work)],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        if completed.returncode:
            raise RuntimeError(f"{name} failed: {completed.stderr.strip()}")
        if ("recast bitmap_count" in completed.stderr) != (name == "roaring"):
            raise RuntimeError(f"{name}: native profile does not match the expected feature state")
        return name, json.loads(completed.stdout)

    if args.jobs < 1:
        parser.error("--jobs must be positive")
    with ThreadPoolExecutor(max_workers=args.jobs) as executor:
        for rule, work in zip(CONTACTS, (C.WORK, args.crowd_work), strict=True):
            for p_rnd in C.P_SENSITIVITY:
                print(f"{rule} p_rnd={p_rnd}", file=sys.stderr, flush=True)
                pending = [executor.submit(worker, build, work, p_rnd) for build in builds.items()]
                results = dict(task.result() for task in pending)
                report["cases"].append(case(results, rule, p_rnd))
    validate_report(report)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
