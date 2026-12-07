#!/usr/bin/env python3
"""Check the SPL -> payload watchdog ownership contract.

The model is host-only: it never writes the watchdog. It enforces that the
phases are contiguous, that exactly one SPL->payload handoff exists, that the
reload budget is shorter than the phase budget, and that the total stays inside
the declared timeout. A contract that claims a measurement stays invalid until
an authorized capture exists.
"""

import argparse
import json
import sys

CONTROL_ADDRESS = 0x030090B0
RESTART_VALUE = 0x000014AF
OWNERS = {"spl", "payload", "stock"}


def to_int(value, field):
    if isinstance(value, int):
        return value
    try:
        return int(value, 0)
    except (TypeError, ValueError):
        raise ValueError("bad %s: %r" % (field, value))


def check(contract):
    errors = []

    register = contract.get("register") or {}
    if to_int(register.get("address"), "register.address") != CONTROL_ADDRESS:
        errors.append("watchdog control address is not 0x030090b0")
    if to_int(register.get("restart_value"), "register.restart_value") != RESTART_VALUE:
        errors.append("watchdog restart value is not 0x14af")
    if contract.get("measured") is not False:
        errors.append("measured must stay false until an authorized capture")

    timeout = to_int(contract.get("timeout_ms"), "timeout_ms")
    if timeout <= 0:
        errors.append("timeout must be positive")

    phases = contract.get("phases") or []
    if not phases:
        errors.append("no phases declared")
        return errors

    handoffs = 0
    previous_owner = None
    expected_start = 0
    total = 0
    for index, phase in enumerate(phases):
        name = phase.get("name", "phase-%d" % index)
        owner = phase.get("owner")
        if owner not in OWNERS:
            errors.append("%s: owner %r is not declared" % (name, owner))
        start = to_int(phase.get("start_ms"), name + ".start_ms")
        budget = to_int(phase.get("budget_ms"), name + ".budget_ms")
        reload_ms = to_int(phase.get("reload_period_ms", 0), name + ".reload_period_ms")
        if start != expected_start:
            errors.append("%s: phase gap or overlap at %d ms (expected %d)"
                          % (name, start, expected_start))
        if budget <= 0:
            errors.append("%s: budget must be positive" % name)
        if reload_ms <= 0 or reload_ms * 2 > budget:
            errors.append("%s: reload period %d ms is not shorter than half "
                          "the budget" % (name, reload_ms))
        if previous_owner is not None and owner != previous_owner:
            if previous_owner == "spl" and owner == "payload":
                handoffs += 1
            else:
                errors.append("%s: unsupported owner transition %s -> %s"
                              % (name, previous_owner, owner))
        previous_owner = owner
        expected_start = start + budget
        total += budget

    if handoffs != 1:
        errors.append("expected exactly one SPL->payload handoff, found %d"
                      % handoffs)
    if total > timeout:
        errors.append("phase budgets total %d ms, beyond the %d ms timeout"
                      % (total, timeout))

    fallback = contract.get("fallback") or {}
    if fallback.get("owner") != "stock":
        errors.append("fallback owner must be stock")
    if fallback.get("trigger") != "watchdog-reset":
        errors.append("fallback trigger must be watchdog-reset")

    return errors


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--contract", required=True)
    parser.add_argument("--json-out")
    args = parser.parse_args(argv)

    try:
        with open(args.contract, encoding="utf-8") as handle:
            contract = json.load(handle)
        errors = check(contract)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print("FAIL: %s" % exc, file=sys.stderr)
        return 2

    report = {
        "schema": "h700-watchdog-ownership-report/v1",
        "verdict": "checked" if not errors else "rejected",
        "measured": contract.get("measured"),
        "errors": errors,
    }
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, sort_keys=True)
            handle.write("\n")

    if errors:
        for message in errors:
            print("FAIL: %s" % message, file=sys.stderr)
        return 3
    print("PASS: watchdog ownership contract")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
