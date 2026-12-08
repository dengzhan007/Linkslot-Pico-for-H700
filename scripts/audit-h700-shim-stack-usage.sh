#!/bin/sh
# Per-function stack-frame inventory for the active P4 BL33 shim sources.
#
# This diagnostic companion compiles each C translation unit with the same
# target/optimization family but without LTO so Clang emits .su records. It
# does NOT estimate a whole call-chain peak, model indirect callback edges, or
# qualify the silicon stack high-water mark.
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
OUT=""
while [ $# -gt 0 ]; do
    case "$1" in
        --out) OUT="$2"; shift 2 ;;
        *) echo "error: unknown argument $1" >&2; exit 2 ;;
    esac
done
[ -n "$OUT" ] || { echo "usage: $0 --out DIR" >&2; exit 2; }
CC="${H700_CC:-clang}"
mkdir -p "$OUT/objects"
COMMON="--target=arm-none-eabi -marm -mcpu=cortex-a53 -mfloat-abi=soft -ffunction-sections -fdata-sections -fno-unwind-tables -std=c11 -ffreestanding -DH700_UART0_DEBUG_ENABLE=1 -DSHIM_MINIMAL_BL33=1 -Wall -Wextra -Werror -fstack-usage"
INC="-I$ROOT/platform/h700 -I$ROOT/platform/h700/boot -I$ROOT/platform/h700/runtime -I$ROOT/platform/h700/arch"
SDINC="-I$ROOT/platform/h700/storage/mmc -I$ROOT/platform/h700/storage/gpt -I$ROOT/platform/h700/storage/fat -I$ROOT/platform/h700/storage/gpt/tests/freestanding_include"
compile() {
    source="$1"; name="$2"; optimization="$3"; includes="$4"
    # Deliberately no -flto: Clang does not emit .su records for LTO bitcode.
    # This pass does not feed the production linker or alter shim.bin.
    # shellcheck disable=SC2086
    $CC $COMMON $optimization $INC $includes -c "$ROOT/$source" \
        -o "$OUT/objects/$name.o"
}
compile platform/h700/boot/shim/h700_shim_main.c main "-O2" ""
compile platform/h700/boot/h700_shim_payload.c payload "-O2" ""
compile platform/h700/boot/h700_shim_boot.c boot "-O2" ""
compile platform/h700/boot/h700_shim_ab.c ab "-O2" ""
compile platform/h700/uart0_inherited.c uart "-O2" ""
compile platform/h700/boot/shim/h700_shim_sd_backend.c sd_backend "-Oz" "$SDINC"
compile platform/h700/storage/mmc/sunxi_sd_card_init.c sd_init "-Oz" "$SDINC"
compile platform/h700/storage/mmc/sunxi_sd_cid.c sd_cid "-Oz" "$SDINC"
compile platform/h700/storage/mmc/sunxi_sd_csd.c sd_csd "-Oz" "$SDINC"
compile platform/h700/storage/mmc/sunxi_h616_sdc0_platform.c sd_platform "-Oz" "$SDINC"
compile platform/h700/storage/mmc/sunxi_h616_sdc0_pins.c sd_pins "-Oz" "$SDINC"
compile platform/h700/storage/mmc/sunxi_mmc_clock.c sd_clock "-Oz" "$SDINC"
compile platform/h700/storage/mmc/sunxi_mmc_module_clock.c sd_module_clock "-Oz" "$SDINC"
compile platform/h700/boot/shim/h700_shim_runtime.c sd_runtime "-O2" "$SDINC"
compile platform/h700/runtime/h700_freestanding_mem.c sd_mem "-Oz" "$SDINC"
compile platform/h700/boot/shim/h700_shim_memcmp.c sd_memcmp "-Oz" "$SDINC"
compile platform/h700/storage/mmc/h700_sunxi_mmc_block_device.c sd_block "-Oz" "$SDINC"
compile platform/h700/storage/mmc/h700_sunxi_mmc_fat.c sd_fat_glue "-Oz" "$SDINC"
compile platform/h700/storage/mmc/sunxi_mmc_pio_read.c sd_pio "-Oz" "$SDINC"
compile platform/h700/storage/fat/fat_ro.c sd_fat_ro "-Oz" "$SDINC"
compile platform/h700/boot/h700_shim_fat_source.c sd_shim_fat "-Oz" "$SDINC"
compile platform/h700/boot/tests/h700_shim_noexfat_stubs.c sd_noexfat "-Oz" "$SDINC"

python3 - "$OUT" <<'PY'
import json, pathlib, sys
root = pathlib.Path(sys.argv[1])
records = []
for path in sorted((root / "objects").glob("*.su")):
    for line in path.read_text(errors="replace").splitlines():
        fields = line.rsplit("\t", 2)
        if len(fields) != 3:
            continue
        location, amount, kind = fields
        try:
            amount = int(amount)
        except ValueError:
            continue
        records.append({
            "object": path.stem,
            "location": location,
            "bytes": amount,
            "kind": kind,
        })
records.sort(key=lambda row: (-row["bytes"], row["object"], row["location"]))
report = {
    "schema": "h700-shim-stack-usage/v1",
    "scope": "per-translation-unit compiler frame sizes; no LTO; not a call-chain peak",
    "production_image_changed": False,
    "silicon_high_water_proven": False,
    "record_count": len(records),
    "max_single_frame_bytes": max((r["bytes"] for r in records), default=None),
    "records": records,
}
(root / "stack-usage.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
print("records=%d max_single_frame=%s bytes" %
      (len(records), report["max_single_frame_bytes"]))
for row in records[:30]:
    print("%5d B  %-18s %s" % (row["bytes"], row["object"], row["location"]))
if not records:
    raise SystemExit("no .su records emitted")
PY
