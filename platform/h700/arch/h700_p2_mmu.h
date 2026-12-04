#ifndef H700_P2_MMU_H
#define H700_P2_MMU_H

#include <stdint.h>

/*
 * P2 step 2: a deliberate, minimal AArch32 section mapping.
 *
 * The minimal BL33 path never runs arch_early_init(), so no page table exists
 * and SCTLR.M is 0 (measured 2026-12-03: 0x30c00822). This module builds and
 * installs exactly one mapping, and nothing else:
 *
 *   0x40000000..0x80000000  1 GiB DRAM     Normal, write-back, write-allocate
 *   0x03000000..0x03100000  SoC MMIO       Device, XN
 *   0x04000000..0x04100000  SDC0           Device, XN   (P3 identification)
 *   0x05000000..0x05100000  UART0          Device, XN
 *   everything else                        fault (no descriptor)
 *
 * The translation table is 16 KiB and must be 16 KiB aligned. It is built in
 * place at H700_P2_MMU_TABLE_BASE, which lies inside the isolated DRAM window
 * that the P1 supplementary test exercised for ~170 s across two cold boots.
 * It is deliberately NOT placed inside the active 32 KiB BL33 loader extent:
 * that range still has no ownership proof and its BSS must not grow by 16 KiB.
 *
 * The table build is a pure function so host tests can assert the exact
 * descriptor values; only h700_p2_enable_mmu() is target-only.
 */

#define H700_P2_MMU_TABLE_ENTRIES 4096u
#define H700_P2_MMU_TABLE_BYTES (H700_P2_MMU_TABLE_ENTRIES * 4u) /* 16 KiB */
#define H700_P2_MMU_TABLE_BASE 0x7f004000u  /* 16 KiB aligned, outside the 32 KiB extent */
#define H700_P2_MMU_SCRATCH_BASE 0x7f000000u /* unchanged scratch page: comparability */
#define H700_P2_MMU_CANARY_BASE 0x7f008000u  /* 4 KiB post-enable canary page */

/* Short-descriptor section bits (AArch32). */
#define H700_P2_DESC_SECTION 0x00000002u
#define H700_P2_DESC_DRAM (0x1c0eu | H700_P2_DESC_SECTION)  /* TEX=001 C=1 B=1 AP=11 */
#define H700_P2_DESC_DEVICE (0x0c14u | H700_P2_DESC_SECTION) /* TEX=000 C=0 B=1 AP=11 XN=1 */
#define H700_P2_DESC_FAULT 0x00000000u

/* Fill a 4096-entry table; every entry starts as a fault. */
void h700_p2_build_table(uint32_t *table);

/* 0 when the table matches the intended map; otherwise the number of deviations. */
uint32_t h700_p2_table_deviation_count(const uint32_t *table);

#if defined(__arm__) && !defined(__aarch64__)
/* Install the table in TTBR0, set DACR to client for all domains, then set
 * SCTLR.M|C|I. Returns the SCTLR value read back after the write, or 0 when the
 * read-back itself reports M still clear. Target-only: not host-testable. */
uint32_t h700_p2_enable_mmu(uint32_t table_base);
#endif

#endif /* H700_P2_MMU_H */
