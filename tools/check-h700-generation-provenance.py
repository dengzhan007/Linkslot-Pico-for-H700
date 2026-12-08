#!/usr/bin/env python3
"""Compare the recorded device marker with the recorded rebuild generation.

P4 of the 2026-12-07 plan: bring the real generation identities into a
reproducible comparison and emit a concrete drift list. This tool never
regenerates anything and never writes a manifest.

Exit codes:
  0  the two recorded values are complete and equal
  2  the record is malformed (missing record, bad hex, missing source)
  3  the values differ: a drift report is printed, deployment stays blocked
"""

import argparse
import json
import re
import sys

HEX64 = re.compile(r"^[0-9a-f]{64}$")
REQUIRED = ("deployed_marker", "rebuild_generation")


def load(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--record", required=True)
    parser.add_argument("--json-out")
    args = parser.parse_args(argv)

    errors = []
    values = {}

    try:
        record = load(args.record)
    except (OSError, ValueError) as exc:
        print("error: cannot read record: %s" % exc, file=sys.stderr)
        return 2

    records = record.get("records") or {}
    for name in REQUIRED:
        entry = records.get(name)
        if not isinstance(entry, dict):
            errors.append("%s: missing record" % name)
            continue
        value = str(entry.get("value") or "")
        if not HEX64.match(value):
            errors.append("%s: value is not 64 hex characters" % name)
        if not entry.get("source"):
            errors.append("%s: missing source" % name)
        values[name] = value

    approvals = record.get("approvals") or {}
    if approvals.get("deployment_approved") is not False:
        errors.append("deployment_approved must stay false in the record")
    if approvals.get("regeneration_approved") is not False:
        errors.append("regeneration_approved must stay false in the record")

    if errors:
        for message in errors:
            print("error: %s" % message, file=sys.stderr)
        return 2

    same = values["deployed_marker"] == values["rebuild_generation"]
    drift_status = str(record.get("drift_status") or "unexplained")
    analysis = record.get("analysis") or {}
    explanation = str(record.get("explanation") or "")
    report = {
        "deployed_marker": values["deployed_marker"],
        "rebuild_generation": values["rebuild_generation"],
        "match": same,
        "drift": [] if same else [
            {
                "field": "generation",
                "deployed": values["deployed_marker"],
                "rebuild": values["rebuild_generation"],
                "status": drift_status,
                "cause": analysis.get("root_cause"),
                "evidence_level": analysis.get("evidence_level"),
            }
        ],
        "explanation": explanation,
        "deployment_approved": False,
        "regeneration_approved": False,
    }

    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, sort_keys=True)

    if not same:
        if drift_status == "explained-mode-mismatch":
            print("EXPLAINED MODE MISMATCH: the recorded generations came from different build modes")
            print("  cause: %s" % (analysis.get("root_cause") or "recorded build-mode difference"))
        else:
            print("DRIFT: the rebuild generation is not the deployed marker")
        print("  deployed: %s" % values["deployed_marker"])
        print("  rebuild : %s" % values["rebuild_generation"])
        print("generation identities remain different; deployment and regeneration stay blocked")
        return 3

    print("MATCH: rebuild generation equals the deployed marker")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
