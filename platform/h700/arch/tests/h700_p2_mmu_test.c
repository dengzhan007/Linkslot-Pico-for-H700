/* Host regression for the P2 section-table builder (no MMU is enabled here). */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#include "h700_p2_mmu.h"

static uint32_t table[H700_P2_MMU_TABLE_ENTRIES];

static int failures;

static void check(int condition, const char *message)
{
    if (!condition) {
        printf("FAIL: %s\n", message);
        ++failures;
    }
}

int main(void)
{
    uint32_t index;

    memset(table, 0xee, sizeof(table));
    h700_p2_build_table(table);

    check(h700_p2_table_deviation_count(table) == 0u,
          "a freshly built table must have zero deviations");

    check(table[0x000] == H700_P2_DESC_FAULT, "address 0 must be unmapped");
    check(table[0x02f] == H700_P2_DESC_FAULT, "0x02f00000 must be unmapped");
    check(table[0x031] == H700_P2_DESC_FAULT, "0x03100000 must be unmapped");
    check(table[0x051] == H700_P2_DESC_FAULT, "0x05100000 must be unmapped");
    check(table[0x3ff] == H700_P2_DESC_FAULT, "0x3ff00000 must be unmapped");
    check(table[0x800] == H700_P2_DESC_FAULT, "0x80000000 must be unmapped");

    check((table[0x030] & 0xfff00000u) == 0x03000000u, "SoC descriptor carries its base");
    check((table[0x030] & 0x3u) == H700_P2_DESC_SECTION, "SoC descriptor is a section");
    check((table[0x030] & 0x8u) == 0u, "SoC descriptor has C cleared");
    check((table[0x030] & 0x10u) != 0u, "SoC descriptor is execute-never");
    check((table[0x041] & 0x3u) == H700_P2_DESC_FAULT, "0x04100000 must stay unmapped");
    check((table[0x03f] & 0x3u) == H700_P2_DESC_FAULT, "0x03f00000 must stay unmapped");
    check((table[0x040] & 0xfff00000u) == 0x04000000u, "SDC0 descriptor carries its base");
    check((table[0x040] & 0x3u) == H700_P2_DESC_SECTION, "SDC0 descriptor is a section");
    check((table[0x040] & 0x8u) == 0u, "SDC0 descriptor has C cleared");
    check((table[0x040] & 0x10u) != 0u, "SDC0 descriptor is execute-never");
    check((table[0x050] & 0x10u) != 0u, "UART descriptor is execute-never");
    check((table[0x050] & 0x8u) == 0u, "UART descriptor has C cleared");

    check((table[0x400] & 0xfff00000u) == 0x40000000u, "DRAM descriptor carries its base");
    check((table[0x400] & 0x8u) != 0u, "DRAM descriptor has C set");
    check((table[0x400] & 0x4u) != 0u, "DRAM descriptor has B set");
    check((table[0x400] & 0x10u) == 0u, "DRAM descriptor stays executable");
    check((table[0x7ff] & 0xfff00000u) == 0x7ff00000u, "last DRAM section carries its base");

    check((table[H700_P2_MMU_TABLE_BASE >> 20] & 0x8u) != 0u,
          "the table page itself must be mapped write-back");
    check((table[H700_P2_MMU_CANARY_BASE >> 20] & 0x8u) != 0u,
          "the canary page must be mapped write-back");
    check((H700_P2_MMU_TABLE_BASE & (H700_P2_MMU_TABLE_BYTES - 1u)) == 0u,
          "table base must be 16 KiB aligned");
    check(H700_P2_MMU_TABLE_BASE >= 0x4a008000u ||
          H700_P2_MMU_TABLE_BASE + H700_P2_MMU_TABLE_BYTES <= 0x4a000000u,
          "table must not overlap the active 32 KiB BL33 extent");
    check(H700_P2_MMU_CANARY_BASE != H700_P2_MMU_SCRATCH_BASE,
          "canary must not overwrite the scratch page used for comparability");

    table[0x500] ^= 0x8u;
    check(h700_p2_table_deviation_count(table) == 1u,
          "a single flipped descriptor must be counted");
    table[0x500] ^= 0x8u;
    check(h700_p2_table_deviation_count(table) == 0u,
          "restoring the descriptor clears the deviation");

    for (index = 0u; index < H700_P2_MMU_TABLE_ENTRIES; ++index)
        table[index] = 0xffffffffu;
    h700_p2_build_table(table);
    check(h700_p2_table_deviation_count(table) == 0u,
          "rebuilding over garbage must produce the same table");

    if (failures != 0) {
        printf("%d check(s) failed\n", failures);
        return 1;
    }
    printf("PASS: h700_p2_mmu section table (%u entries)\n", H700_P2_MMU_TABLE_ENTRIES);
    return 0;
}