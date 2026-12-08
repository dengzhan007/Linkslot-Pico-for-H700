#!/usr/bin/env python3
"""Unit tests for the TOC FNV constant decoder in build-h700-spl-direct.py.

Regression for the CI false reading `0x78760000`: objdump appends a comment
to `mov w2, #0x89ec`, and the decoder used to treat the comment as part of
the immediate, silently dropping the low half of the constant.
"""

import importlib.util
import os

HERE = os.path.dirname(os.path.abspath(__file__))
BUILDER = os.path.join(HERE, "build-h700-spl-direct.py")

spec = importlib.util.spec_from_file_location("build_h700_spl_direct", BUILDER)
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

failures = []


def check(condition, message):
    if not condition:
        failures.append(message)
        print("FAIL: %s" % message)


def decode(text):
    return [entry["value"] for entry in builder.compared_constants(text)]


GNU = "\n".join([
    "   b0:\td2a84004 \tmov\tx4, #0x42f40000",
    "   e4:\t529d13c2 \tmov\tw2, #0x89ec                    \t// #35212",
    "   e8:\t72b1d362 \tmovk\tw2, #0x7876, lsl #16",
    "   ec:\t6b02001f \tcmp\tw0, w2",
])

LLVM = "\n".join([
    "       e4: 529d13c2      mov     w2, #35308",
    "       e8: 72b1d362      movk    w2, #30838, lsl #16",
    "       ec: 6b02001f      cmp     w0, w2",
])

WRONG = "\n".join([
    "   e4:\t529d13c2 \tmov\tw2, #0x1e84                    \t// #7812",
    "   e8:\t72b1d362 \tmovk\tw2, #0x8e9b, lsl #16",
    "   ec:\t6b02001f \tcmp\tw0, w2",
])

REGISTER_MOV = "\n".join([
    "   e4:\t2a0303e2 \tmov\tw2, w3",
    "   e8:\t72b1d362 \tmovk\tw2, #0x7876, lsl #16",
    "   ec:\t6b02001f \tcmp\tw0, w2",
])

check(decode(GNU) == [0x787689EC], "GNU comments must not hide the low half")
check(decode(LLVM) == [0x787689EC], "decimal immediates must decode")
check(decode(WRONG) == [0x8E9B1E84], "the package constant must decode")
check(decode(REGISTER_MOV) == [0x78760000],
      "a register mov must clear the tracked low half")

if failures:
    print("h700-spl-disasm: %d failure(s)" % len(failures))
    raise SystemExit(1)
print("h700-spl-disasm: all checks passed")
