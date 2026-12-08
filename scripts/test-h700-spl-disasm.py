#!/usr/bin/env python3
"""Unit tests for the TOC FNV constant decoder in build-h700-spl-direct.py.

Regressions cover objdump comments, decimal immediates, register moves, and
64-bit address comparisons that must not be truncated, and either CMP operand order.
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


def decode(text, both_sides=False):
    return [entry["value"] for entry in builder.compared_constants(text, both_sides=both_sides)]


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

POINTER_COMPARE = "\n".join([
    "   e0:\t9143c084 \tadd\tx4, x4, #0xd00",
    "   e4:\teb04005f \tcmp\tx2, x4",
])

REVERSED_FNV_COMPARE = "\n".join([
    "   10c:\t528a45a0 \tmov\tw0, #0x522d",
    "   110:\t72cf1520 \tmovk\tw0, #0x78a9, lsl #16",
    "   114:\t6b00003f \tcmp\tw1, w0",
])

FNV_AFTER_POINTER_COMPARE = "\n".join([
    "   e0:\t9143c084 \tadd\tx4, x4, #0xd00",
    "   e4:\teb04005f \tcmp\tx2, x4",
    "   e8:\t5296a6a2 \tmov\tw2, #0xb53f",
    "   ec:\t72cd9882 \tmovk\tw2, #0x6cc4, lsl #16",
    "   f0:\t6b02001f \tcmp\tw0, w2",
])

check(decode(GNU) == [0x787689EC], "GNU comments must not hide the low half")
check(decode(LLVM) == [0x787689EC], "decimal immediates must decode")
check(decode(WRONG) == [0x8E9B1E84], "the package constant must decode")
check(decode(REGISTER_MOV) == [0x78760000],
      "a register mov must clear the tracked low half")
check(decode(POINTER_COMPARE) == [],
      "64-bit pointer comparisons must not be truncated to 32-bit constants")
check(decode(FNV_AFTER_POINTER_COMPARE) == [0x6CC4B53F],
      "the W-register FNV compare must survive a preceding X-register compare")
check(decode(REVERSED_FNV_COMPARE, both_sides=True) == [0x78A9522D],
      "the reversed CMP operand order must retain the O0 FNV constant")
preimage = builder.fnv_preimage_constant(0x78A9522D)
check(preimage == 0x6CC4B53F,
      "FNV prime inverse must derive the optimized pre-multiply compare")
check(((preimage * 16777619) & 0xFFFFFFFF) == 0x78A9522D,
      "optimized pre-multiply compare must be equivalent modulo 2^32")

if failures:
    print("h700-spl-disasm: %d failure(s)" % len(failures))
    raise SystemExit(1)
print("h700-spl-disasm: all checks passed")
