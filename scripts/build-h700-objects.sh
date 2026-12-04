#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
H700_ARCH="${H700_ARCH:-aarch64}"
H700_A32_STATE="${H700_A32_STATE:-arm}"
CC="${H700_CC:-${AARCH64_CC:-clang}}"
CXX="${H700_CXX:-${AARCH64_CXX:-clang++}}"
OBJDUMP="${LLVM_OBJDUMP:-llvm-objdump}"

for tool in "$CC" "$CXX" "$OBJDUMP"; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        echo "error: required tool '$tool' not found" >&2
        exit 1
    fi
done

case "$H700_ARCH" in
    aarch64)
        TARGET_FLAGS=(
            --target=aarch64-none-elf
            -mcpu=cortex-a53
            -mgeneral-regs-only
        )
        EXPECTED_ARCH="aarch64"
        OUTPUT_VARIANT="aarch64"
        C_PROBE="$ROOT/platform/h700/arch/compile_probe.c"
        ASM_PROBE="$ROOT/platform/h700/arch/compile_probe.S"
        CPP_PROBE="$ROOT/platform/h700/arch/compile_probe.cpp"
        ;;
    aarch32)
        # GammaOS LK defaults ENABLE_THUMB=true: normal C/C++ objects use
        # Thumb-2, while its startup/exception assembly remains ARM state.
        # Exercise both modes so the HAL is not accidentally ARM-state-only.
        case "$H700_A32_STATE" in
            arm)   A32_STATE_FLAGS=(-marm) ;;
            thumb) A32_STATE_FLAGS=(-mthumb) ;;
            *)
                echo "error: H700_A32_STATE must be 'arm' or 'thumb' (got '$H700_A32_STATE')" >&2
                exit 2
                ;;
        esac
        TARGET_FLAGS=(
            --target=armv7a-none-eabi
            -mcpu=cortex-a53
            "${A32_STATE_FLAGS[@]}"
            -mfpu=neon-vfpv4
            -mfloat-abi=softfp
        )
        OUTPUT_VARIANT="aarch32-$H700_A32_STATE"
        EXPECTED_ARCH="arm"
        C_PROBE="$ROOT/platform/h700/arch/compile_probe_a32.c"
        ASM_PROBE="$ROOT/platform/h700/arch/compile_probe_a32.S"
        CPP_PROBE="$ROOT/platform/h700/arch/compile_probe_a32.cpp"
        ;;
    *)
        echo "error: H700_ARCH must be 'aarch64' or 'aarch32' (got '$H700_ARCH')" >&2
        exit 2
        ;;
esac

OUT_DIR="${OUT_DIR:-$ROOT/build/h700-arch-check/$OUTPUT_VARIANT}"
mkdir -p "$OUT_DIR"

COMMON_FLAGS=(
    "${TARGET_FLAGS[@]}"
    -ffreestanding
    -fno-builtin
    -fno-stack-protector
    -fno-pic
    -fno-pie
    -fno-unwind-tables
    -fno-asynchronous-unwind-tables
    -Wall
    -Wextra
    -Werror
)

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -c "$C_PROBE" \
    -o "$OUT_DIR/compile_probe.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/storage/mmc" \
    -c "$ROOT/platform/h700/storage/mmc/h700_mmc_board_profile.c" \
    -o "$OUT_DIR/h700_mmc_board_profile.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/power" \
    -c "$ROOT/platform/h700/power/h700_cpu_performance_policy.c" \
    -o "$OUT_DIR/h700_cpu_performance_policy.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/power" \
    -c "$ROOT/platform/h700/power/h700_cpu_performance_service.c" \
    -o "$OUT_DIR/h700_cpu_performance_service.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/power" \
    -c "$ROOT/platform/h700/power/h700_cpu_performance_runtime.c" \
    -o "$OUT_DIR/h700_cpu_performance_runtime.o"
"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/power" \
    -c "$ROOT/platform/h700/power/h700_rg34xx_power_led.c" \
    -o "$OUT_DIR/h700_rg34xx_power_led.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/runtime" \
    -I"$ROOT/platform/h700/runtime/tests/freestanding_include" \
    -c "$ROOT/platform/h700/runtime/lk_heap_service.c" \
    -o "$OUT_DIR/h700_lk_heap_service.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/runtime" \
    -c "$ROOT/platform/h700/runtime/h700_arch_timer.c" \
    -o "$OUT_DIR/h700_arch_timer.o"
"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/runtime" \
    -c "$ROOT/platform/h700/runtime/h700_arch_timer_deadline.c" \
    -o "$OUT_DIR/h700_arch_timer_deadline.o"
"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/runtime" \
    -c "$ROOT/platform/h700/runtime/h700_bl33_entry_snapshot.c" \
    -o "$OUT_DIR/h700_bl33_entry_snapshot.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/runtime" \
    -c "$ROOT/platform/h700/runtime/h700_runtime_binding.c" \
    -o "$OUT_DIR/h700_runtime_binding.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/runtime" \
    -c "$ROOT/platform/h700/runtime/h700_runtime_boot.c" \
    -o "$OUT_DIR/h700_runtime_boot.o"
"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/runtime" \
    -c "$ROOT/platform/h700/runtime/input_queue.c" \
    -o "$OUT_DIR/input_queue.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/runtime" \
    -c "$ROOT/platform/h700/runtime/h700_rg34xx_input_poller.c" \
    -o "$OUT_DIR/h700_rg34xx_input_poller.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/runtime" \
    -c "$ROOT/platform/h700/runtime/h700_rg34xx_input_map.c" \
    -o "$OUT_DIR/h700_rg34xx_input_map.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/runtime" \
    -c "$ROOT/platform/h700/runtime/h700_rg34xx_input_scan.c" \
    -o "$OUT_DIR/h700_rg34xx_input_scan.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/display" \
    -c "$ROOT/platform/h700/display/h700_display_refresh_policy.c" \
    -o "$OUT_DIR/h700_display_refresh_policy.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/arch" \
    -c "$ROOT/platform/h700/arch/h700_physical_memory.c" \
    -o "$OUT_DIR/h700_physical_memory.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/arch/tests/freestanding_include" \
    -c "$ROOT/platform/h700/arch/h700_pio_mmu_mapping.c" \
    -o "$OUT_DIR/h700_pio_mmu_mapping.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 -I"$ROOT/platform/h700/arch" -c "$ROOT/platform/h700/arch/h700_data_abort_recovery.c" -o "$OUT_DIR/h700_data_abort_recovery.o"

if [[ "$H700_ARCH" == "aarch32" ]]; then
    # The source selects ARM state itself, even when the C variant is Thumb-2.
    "$CC" "${COMMON_FLAGS[@]}" -c "$ROOT/platform/h700/arch/h700_syscfg_probe.S" -o "$OUT_DIR/h700_syscfg_probe.o"
    format="$("$OBJDUMP" -f "$OUT_DIR/h700_syscfg_probe.o")"
    if ! grep -q "architecture: arm" <<<"$format"; then
        echo "error: H700 SYS_CFG diagnostic probe is not an ARM-state object" >&2
        printf '%s\\n' "$format" >&2
        exit 1
    fi
fi

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -c "$ROOT/target/rg34xx_h700/init.c" \
    -o "$OUT_DIR/rg34xx_h700_target_init.o"

# Compile the opt-in UART0 path even though normal builds leave it disabled.
"$CC" "${COMMON_FLAGS[@]}" -std=c11 -DH700_UART0_DEBUG_ENABLE=1 \
    -c "$ROOT/platform/h700/uart0_inherited.c" \
    -o "$OUT_DIR/h700_uart0_inherited.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/storage/mmc" \
    -c "$ROOT/platform/h700/storage/mmc/sunxi_mmc_clock.c" \
    -o "$OUT_DIR/sunxi_mmc_clock.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/storage/mmc" \
    -c "$ROOT/platform/h700/storage/mmc/sunxi_mmc_module_clock.c" \
    -o "$OUT_DIR/sunxi_mmc_module_clock.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/storage/mmc" \
    -c "$ROOT/platform/h700/storage/mmc/sunxi_mmc_pio_read.c" \
    -o "$OUT_DIR/sunxi_mmc_pio_read.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/storage/gpt/tests/freestanding_include" \
    -I"$ROOT/platform/h700/storage/mmc" \
    -c "$ROOT/platform/h700/storage/mmc/sunxi_sd_card_init.c" \
    -o "$OUT_DIR/sunxi_sd_card_init.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/storage/mmc" \
    -c "$ROOT/platform/h700/storage/mmc/h700_p3_sd_probe.c" \
    -o "$OUT_DIR/h700_p3_sd_probe.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/storage/mmc" \
    -c "$ROOT/platform/h700/storage/mmc/h700_mmc_dma_guard.c" \
    -o "$OUT_DIR/h700_mmc_dma_guard.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/storage/mmc" \
    -c "$ROOT/platform/h700/storage/mmc/h700_mmc_clock_ladder.c" \
    -o "$OUT_DIR/h700_mmc_clock_ladder.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/storage/mmc" \
    -c "$ROOT/platform/h700/storage/mmc/h700_mmc_speed_sweep.c" \
    -o "$OUT_DIR/h700_mmc_speed_sweep.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/runtime" \
    -c "$ROOT/platform/h700/runtime/h700_freestanding_mem.c" \
    -o "$OUT_DIR/h700_freestanding_mem.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/storage/mmc" \
    -c "$ROOT/platform/h700/storage/mmc/sunxi_h616_sdc0_platform.c" \
    -o "$OUT_DIR/sunxi_h616_sdc0_platform.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/storage/mmc" \
    -c "$ROOT/platform/h700/storage/mmc/sunxi_h616_sdc0_pins.c" \
    -o "$OUT_DIR/sunxi_h616_sdc0_pins.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/storage/gpt/tests/freestanding_include" \
    -I"$ROOT/platform/h700/storage/mmc" \
    -I"$ROOT/platform/h700/storage/gpt" \
    -c "$ROOT/platform/h700/storage/mmc/h700_sunxi_sdc0_readonly_scan.c" \
    -o "$OUT_DIR/h700_sunxi_sdc0_readonly_scan.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/storage/mmc" \
    -I"$ROOT/platform/h700/storage/gpt" \
    -c "$ROOT/platform/h700/storage/mmc/h700_sunxi_mmc_block_device.c" \
    -o "$OUT_DIR/h700_sunxi_mmc_block_device.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/storage/mmc" \
    -c "$ROOT/platform/h700/storage/mmc/sunxi_sd_csd.c" \
    -o "$OUT_DIR/sunxi_sd_csd.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/storage/mmc" \
    -c "$ROOT/platform/h700/storage/mmc/sunxi_sd_cid.c" \
    -o "$OUT_DIR/sunxi_sd_cid.o"
"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/storage/mmc" \
    -c "$ROOT/platform/h700/storage/mmc/h700_sd_card_expectation.c" \
    -o "$OUT_DIR/h700_sd_card_expectation.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/boot" \
    -c "$ROOT/platform/h700/boot/h700_shim_payload.c" \
    -o "$OUT_DIR/h700_shim_payload.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/boot" \
    -I"$ROOT/platform/h700/storage/fat" \
    -c "$ROOT/platform/h700/boot/h700_shim_fat_source.c" \
    -o "$OUT_DIR/h700_shim_fat_source.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/boot" \
    -c "$ROOT/platform/h700/boot/h700_shim_ab.c" \
    -o "$OUT_DIR/h700_shim_ab.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/boot" \
    -c "$ROOT/platform/h700/boot/h700_diag_line.c" \
    -o "$OUT_DIR/h700_diag_line.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/boot" \
    -c "$ROOT/platform/h700/boot/h700_sha256.c" \
    -o "$OUT_DIR/h700_sha256.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/boot" \
    -c "$ROOT/platform/h700/boot/h700_update_pkg.c" \
    -o "$OUT_DIR/h700_update_pkg.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/boot" \
    -c "$ROOT/platform/h700/boot/h700_update_flow.c" \
    -o "$OUT_DIR/h700_update_flow.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/boot" \
    -c "$ROOT/platform/h700/boot/h700_update_result.c" \
    -o "$OUT_DIR/h700_update_result.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/boot" \
    -c "$ROOT/platform/h700/boot/h700_shim_installer.c" \
    -o "$OUT_DIR/h700_shim_installer.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/boot" -I"$ROOT/platform/h700/storage/fat" \
    -c "$ROOT/platform/h700/boot/h700_shim_install_fat.c" \
    -o "$OUT_DIR/h700_shim_install_fat.o"
"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/boot" \
    -c "$ROOT/platform/h700/boot/h700_shim_boot.c" \
    -o "$OUT_DIR/h700_shim_boot.o"
"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/arch" \
    -c "$ROOT/platform/h700/arch/h700_gicv2.c" \
    -o "$OUT_DIR/h700_gicv2.o"
"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/arch" \
    -c "$ROOT/platform/h700/arch/h700_gicv2_dispatch.c" \
    -o "$OUT_DIR/h700_gicv2_dispatch.o"
"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/arch" \
    -c "$ROOT/platform/h700/arch/h700_irq_bridge.c" \
    -o "$OUT_DIR/h700_irq_bridge.o"
"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/arch" \
    -c "$ROOT/platform/h700/arch/h700_fault_report.c" \
    -o "$OUT_DIR/h700_fault_report.o"
"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/arch" \
    -c "$ROOT/platform/h700/arch/h700_fault_bridge.c" \
    -o "$OUT_DIR/h700_fault_bridge.o"
"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700" -I"$ROOT/platform/h700/runtime" -I"$ROOT/platform/h700/arch" \
    -c "$ROOT/platform/h700/runtime/h700_fault_uart.c" \
    -o "$OUT_DIR/h700_fault_uart.o"
"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/arch" \
    -c "$ROOT/platform/h700/arch/h700_vector_base.c" \
    -o "$OUT_DIR/h700_vector_base.o"
"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/arch" \
    -c "$ROOT/platform/h700/arch/h700_p2_mmu_cache.c" \
    -o "$OUT_DIR/h700_p2_mmu_cache.o"
"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/arch" \
    -c "$ROOT/platform/h700/arch/h700_ppi_profile.c" \
    -o "$OUT_DIR/h700_ppi_profile.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/storage/gpt/tests/freestanding_include" \
    -I"$ROOT/platform/h700/storage/gpt" \
    -c "$ROOT/platform/h700/storage/gpt/h700_gpt_readonly.c" \
    -o "$OUT_DIR/h700_gpt_readonly.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/storage/gpt/tests/freestanding_include" \
    -I"$ROOT/platform/h700/storage/gpt" \
    -I"$ROOT/platform/h700/storage/mmc" \
    -I"$ROOT/platform/h700/storage/fat" \
    -c "$ROOT/platform/h700/storage/mmc/h700_sunxi_mmc_fat.c" \
    -o "$OUT_DIR/h700_sunxi_mmc_fat.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/runtime/include" \
    -I"$ROOT/platform/h700/storage/gpt/tests/freestanding_include" \
    -I"$ROOT/platform/h700/storage/gpt" \
    -I"$ROOT/platform/h700/storage/mmc" \
    -I"$ROOT/platform/h700/storage/fat" \
    -c "$ROOT/platform/h700/storage/mmc/h700_fat_vfs_backend.c" \
    -o "$OUT_DIR/h700_fat_vfs_backend.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/storage/fat" \
    -c "$ROOT/platform/h700/storage/fat/fat_ro.c" \
    -o "$OUT_DIR/fat_ro.o"

"$CC" "${COMMON_FLAGS[@]}" -std=c11 \
    -I"$ROOT/platform/h700/storage/fat" \
    -c "$ROOT/platform/h700/storage/fat/fat_exfat.c" \
    -o "$OUT_DIR/fat_exfat.o"

"$CC" "${COMMON_FLAGS[@]}" -c \
    "$ASM_PROBE" \
    -o "$OUT_DIR/compile_probe_asm.o"

"$CXX" "${COMMON_FLAGS[@]}" -nostdinc++ -fno-exceptions -fno-rtti \
    -fno-threadsafe-statics -fno-use-cxa-atexit -std=c++17 \
    -c "$CPP_PROBE" \
    -o "$OUT_DIR/compile_probe_cpp.o"

for object in "$OUT_DIR/compile_probe.o" "$OUT_DIR/compile_probe_asm.o" "$OUT_DIR/compile_probe_cpp.o" "$OUT_DIR/h700_mmc_board_profile.o" "$OUT_DIR/h700_cpu_performance_policy.o" "$OUT_DIR/h700_cpu_performance_service.o" "$OUT_DIR/h700_cpu_performance_runtime.o" "$OUT_DIR/h700_rg34xx_power_led.o" "$OUT_DIR/h700_lk_heap_service.o" "$OUT_DIR/h700_arch_timer.o" "$OUT_DIR/h700_arch_timer_deadline.o" "$OUT_DIR/h700_bl33_entry_snapshot.o" "$OUT_DIR/h700_runtime_binding.o" "$OUT_DIR/h700_runtime_boot.o" "$OUT_DIR/input_queue.o" "$OUT_DIR/h700_rg34xx_input_poller.o" "$OUT_DIR/h700_rg34xx_input_map.o" "$OUT_DIR/h700_rg34xx_input_scan.o" "$OUT_DIR/h700_display_refresh_policy.o" "$OUT_DIR/h700_physical_memory.o" "$OUT_DIR/h700_pio_mmu_mapping.o" "$OUT_DIR/h700_data_abort_recovery.o" "$OUT_DIR/rg34xx_h700_target_init.o" "$OUT_DIR/h700_uart0_inherited.o" "$OUT_DIR/sunxi_mmc_clock.o" "$OUT_DIR/sunxi_mmc_module_clock.o" "$OUT_DIR/sunxi_mmc_pio_read.o" "$OUT_DIR/sunxi_sd_csd.o" "$OUT_DIR/sunxi_sd_cid.o" "$OUT_DIR/h700_sd_card_expectation.o" "$OUT_DIR/h700_shim_payload.o" "$OUT_DIR/h700_shim_fat_source.o" "$OUT_DIR/h700_shim_ab.o" "$OUT_DIR/h700_diag_line.o" "$OUT_DIR/h700_sha256.o" "$OUT_DIR/h700_update_pkg.o" "$OUT_DIR/h700_update_flow.o" "$OUT_DIR/h700_update_result.o" "$OUT_DIR/h700_shim_installer.o" "$OUT_DIR/h700_shim_install_fat.o" "$OUT_DIR/h700_shim_boot.o" "$OUT_DIR/h700_gicv2.o" "$OUT_DIR/h700_gicv2_dispatch.o" "$OUT_DIR/h700_irq_bridge.o" "$OUT_DIR/h700_fault_report.o" "$OUT_DIR/h700_fault_bridge.o" "$OUT_DIR/h700_fault_uart.o" "$OUT_DIR/h700_vector_base.o" "$OUT_DIR/h700_p2_mmu_cache.o" "$OUT_DIR/h700_ppi_profile.o" "$OUT_DIR/sunxi_sd_card_init.o" "$OUT_DIR/h700_p3_sd_probe.o" "$OUT_DIR/h700_mmc_dma_guard.o" "$OUT_DIR/h700_mmc_clock_ladder.o" "$OUT_DIR/h700_mmc_speed_sweep.o" "$OUT_DIR/h700_freestanding_mem.o" "$OUT_DIR/sunxi_h616_sdc0_platform.o" "$OUT_DIR/sunxi_h616_sdc0_pins.o" "$OUT_DIR/h700_sunxi_mmc_block_device.o" "$OUT_DIR/h700_sunxi_sdc0_readonly_scan.o" "$OUT_DIR/h700_gpt_readonly.o" "$OUT_DIR/h700_sunxi_mmc_fat.o" "$OUT_DIR/h700_fat_vfs_backend.o" "$OUT_DIR/fat_ro.o" "$OUT_DIR/fat_exfat.o"; do
    format="$("$OBJDUMP" -f "$object")"
    if ! grep -q "architecture: $EXPECTED_ARCH" <<<"$format"; then
        echo "error: $object does not match the requested H700 architecture ($H700_ARCH)" >&2
        printf '%s\n' "$format" >&2
        exit 1
    fi
    echo "$object: $H700_ARCH object OK"
done

if [[ "$H700_ARCH" == "aarch32" ]]; then
    echo "H700 compile-only AArch32 $H700_A32_STATE C/C++ + ARM-state assembly check passed."
else
    echo "H700 compile-only AArch64 architecture check passed."
fi
echo "Note: this is compile-only. It does not provide a C/C++ runtime, link the full LK/HAL image, establish a BL33 load range, execute a payload, or validate H700 hardware."
