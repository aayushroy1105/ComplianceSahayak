"""Inspect the current Legal Metrology draft or evaluate a synthetic observation."""

import argparse
import json
import runpy
from collections import Counter
from hashlib import sha256
from pathlib import Path


DRAFT = Path(__file__).resolve().parents[2] / "docs/legal/uq-001-uq-002/draft-ruleset-v1"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", help="Stable candidate ID from the draft")
    parser.add_argument("--fixture", type=Path, help="JSON object with synthetic observations")
    args = parser.parse_args()
    if args.fixture and not args.candidate:
        parser.error("--fixture requires --candidate")

    draft = runpy.run_path(str(DRAFT / "evaluate.py"))
    config = draft["CONFIG"]
    rules = draft["RULES"]
    if config.get("enabled_in_production") is not False or config.get("qualified_human_approval") is not None:
        parser.error("Expected a research-only ruleset with no qualified legal approval")
    output = {
        "mode": "SYNTHETIC_REVIEW_ONLY",
        "ruleset": DRAFT.name,
        "rules_sha256": sha256((DRAFT / "rules.json").read_bytes()).hexdigest(),
        "research_cutoff": config["cutoff"],
    }
    if args.candidate:
        rule = rules.get(args.candidate)
        if rule is None:
            parser.error(f"Unknown draft candidate: {args.candidate}")
        output["candidate"] = rule
        if args.fixture:
            try:
                observations = json.loads(args.fixture.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                parser.error(f"Cannot read synthetic fixture: {exc}")
            if not isinstance(observations, dict) or observations.get("synthetic") is not True:
                parser.error("Fixture must be an object with synthetic set to true")
            output["assessment"] = draft["evaluate"](args.candidate, observations)._asdict()
    else:
        output["counts"] = dict(Counter(rule["category"] for rule in rules.values()))
        output["candidates"] = [
            {key: rule[key] for key in ("candidate_id", "provision", "category", "status")}
            for rule in rules.values()
        ]
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
