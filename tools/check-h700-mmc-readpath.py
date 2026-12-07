#!/usr/bin/env python3
"""Check the recorded sunxi-mmc TOC read-path audit (T1).

The record lists every reachable register access of

    sunxi_mmc_send_cmd_legacy -> sunxi_mmc_send_cmd_common -> mmc_trans_data_by_cpu

together with its failure exits. This tool verifies the record is complete and
internally consistent, and that the path programs no IDMAC register. It cannot
prove the trace is exhaustive on its own; it prevents silent narrowing.

Exit codes:
  0  the record is complete and consistent
  2  the record is malformed
  5  the record is consistent but still carries an unknown/incomplete marker
"""

import argparse
import json
import re
import sys

REQUIRED = ("schema", "source", "registers", "sites", "branches",
            "dma_enabled", "status")
SITE_FIELDS = ("id", "fn", "line", "reg", "dir", "semantics")
CHAIN = ("sunxi_mmc_send_cmd_common", "mmc_trans_data_by_cpu")
DMA_REGS = ("dmac", "dlba", "idst", "idie")
DIRS = ("r", "w", "rmw")
SHA64 = re.compile(r"^[0-9a-f]{64}$")


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--record", required=True)
    args = parser.parse_args(argv)

    errors = []
    try:
        with open(args.record, encoding="utf-8") as handle:
            record = json.load(handle)
    except (OSError, ValueError) as exc:
        print("error: cannot read record: %s" % exc, file=sys.stderr)
        return 2

    for key in REQUIRED:
        if key not in record:
            errors.append("missing top-level key %r" % key)
    if errors:
        for message in errors:
            print("error: %s" % message, file=sys.stderr)
        return 2

    source = record["source"]
    for key in ("file", "sha256", "header", "header_sha256"):
        if not source.get(key):
            errors.append("source.%s is empty" % key)
    for key in ("sha256", "header_sha256"):
        value = str(source.get(key, ""))
        if not SHA64.match(value):
            errors.append("source.%s is not a lowercase sha256" % key)

    registers = record["registers"]
    if not isinstance(registers, dict) or not registers:
        errors.append("registers map is empty")
        registers = {}
    for name, offset in registers.items():
        if not isinstance(offset, int) or offset % 4 or not 0 <= offset < 0x400:
            errors.append("register %r has a bad offset %r" % (name, offset))

    if record["dma_enabled"] is not False:
        errors.append("dma_enabled must stay false")

    if record.get("dma_register_accesses_in_path"):
        errors.append("the read path must not touch IDMAC registers")
    if record.get("indirect_calls_in_path"):
        errors.append("an indirect call in the read path must be resolved first")

    sites = record["sites"]
    if not isinstance(sites, list) or not sites:
        errors.append("sites list is empty")
        sites = []

    seen_ids = set()
    seen_fns = set()
    for site in sites:
        sid = site.get("id", "<no id>")
        for field in SITE_FIELDS:
            if not site.get(field) and site.get(field) != 0:
                errors.append("%s: missing %s" % (sid, field))
        if sid in seen_ids:
            errors.append("%s: duplicate site id" % sid)
        seen_ids.add(sid)
        reg = site.get("reg")
        if reg not in registers:
            errors.append("%s: unknown register %r" % (sid, reg))
        if reg in DMA_REGS:
            errors.append("%s: read path touches IDMAC register %r" % (sid, reg))
        if site.get("dir") not in DIRS:
            errors.append("%s: bad direction %r" % (sid, site.get("dir")))
        line = site.get("line")
        if not isinstance(line, int) or line <= 0:
            errors.append("%s: bad line %r" % (sid, line))
        seen_fns.add(site.get("fn"))

    for fn in CHAIN:
        if fn not in seen_fns:
            errors.append("chain function %r has no recorded sites" % fn)

    branches = record["branches"]
    if not isinstance(branches, list) or not branches:
        errors.append("branches list is empty")
    for branch in branches or []:
        for field in ("id", "condition", "outcome", "kind"):
            if not branch.get(field):
                errors.append("%s: missing %s" % (branch.get("id", "<no id>"), field))

    if errors:
        for message in errors:
            print("error: %s" % message, file=sys.stderr)
        return 2

    print("recorded sites=%d branches=%d dma=disabled"
          % (len(sites), len(branches)))

    if record["status"] != "audited-host":
        print("INCOMPLETE: %s" % record["status"])
        return 5

    print("PASS: read path is fully described for the recorded source")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
