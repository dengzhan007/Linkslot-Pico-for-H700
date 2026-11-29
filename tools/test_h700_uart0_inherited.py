#!/usr/bin/env python3
"""Host-only tests for the opt-in, inherited-state UART0 byte writer."""
import pathlib, subprocess, tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCE = ROOT / "platform/h700/uart0_inherited.c"

HARNESS = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include "platform/h700/uart0_inherited.h"

static unsigned reads, writes, ready_after;
static uintptr_t read_address, write_address;
static uint32_t written_value;
uint32_t h700_uart0_test_read32(uintptr_t address) {
    assert(address == H700_UART0_BASE + H700_UART0_USR);
    read_address = address; reads++;
    return reads > ready_after ? H700_UART0_USR_TFNF : 0;
}
void h700_uart0_test_write32(uintptr_t address, uint32_t value) {
    assert(address == H700_UART0_BASE + H700_UART0_THR);
    write_address = address; written_value = value; writes++;
}
static void reset(unsigned ready) { reads=0; writes=0; ready_after=ready; read_address=0; write_address=0; written_value=0; }
int main(void) {
    reset(0);
    assert(h700_uart0_putc_inherited('A') == 0);
    assert(reads == 1 && writes == 1 && written_value == 'A');
    assert(read_address == H700_UART0_BASE + H700_UART0_USR);
    assert(write_address == H700_UART0_BASE + H700_UART0_THR);

    reset(2);
    assert(h700_uart0_putc_inherited('B') == 0);
    assert(reads == 3 && writes == 1 && written_value == 'B');

    reset(99);
    assert(h700_uart0_putc_inherited('C') == -1);
    assert(reads == H700_UART0_POLL_LIMIT && writes == 0);

    puts("UART0 inherited-state host tests: PASS");
    return 0;
}
'''

DISABLED_HARNESS = r'''
#include <assert.h>
#include <stdint.h>
#include "platform/h700/uart0_inherited.h"
uint32_t h700_uart0_test_read32(uintptr_t address) { (void)address; assert(0); return 0; }
void h700_uart0_test_write32(uintptr_t address, uint32_t value) { (void)address; (void)value; assert(0); }
int main(void) { assert(h700_uart0_putc_inherited('X') == -2); return 0; }
'''

def build_and_run(tmp: pathlib.Path, name: str, harness: str, enabled: bool) -> None:
    cfile = tmp / f"{name}.c"
    binary = tmp / name
    cfile.write_text(harness)
    cmd = ["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
           "-DH700_UART0_HOST_TEST=1", f"-DH700_UART0_DEBUG_ENABLE={1 if enabled else 0}",
           "-DH700_UART0_POLL_LIMIT=4", "-I", str(ROOT), str(SOURCE), str(cfile), "-o", str(binary)]
    subprocess.run(cmd, check=True, cwd=ROOT)
    subprocess.run([str(binary)], check=True, cwd=ROOT)

def main() -> None:
    platform_rules = (ROOT / "platform/h700/rules.mk").read_text()
    target_rules = (ROOT / "target/rg34xx_h700/rules.mk").read_text()
    debug_backend = (ROOT / "platform/h700/debug.c").read_text()
    assert "ifeq ($(H700_UART0_DEBUG_ENABLE),yes)" in platform_rules
    assert "OBJS += $(LOCAL_DIR)/uart0_inherited.o" in platform_rules
    assert "H700_UART0_DEBUG_ENABLE" not in target_rules
    assert "#if defined(H700_UART0_DEBUG_ENABLE) && H700_UART0_DEBUG_ENABLE" in debug_backend
    assert "h700_uart0_putc_inherited" in debug_backend
    with tempfile.TemporaryDirectory(prefix="h700-uart0-test-") as directory:
        tmp = pathlib.Path(directory)
        build_and_run(tmp, "enabled", HARNESS, True)
        build_and_run(tmp, "disabled", DISABLED_HARNESS, False)
    print("H700 UART0 inherited-state tests: PASS")

if __name__ == "__main__": main()
