#include "h700_p2_mmu.h"

#define H700_P2_SECTION_SHIFT 20u
#define H700_P2_DRAM_FIRST (0x40000000u >> H700_P2_SECTION_SHIFT)
#define H700_P2_DRAM_LAST (0x80000000u >> H700_P2_SECTION_SHIFT)
#define H700_P2_SOC_INDEX (0x03000000u >> H700_P2_SECTION_SHIFT)
#define H700_P2_SDC0_INDEX (0x04000000u >> H700_P2_SECTION_SHIFT)
#define H700_P2_UART_INDEX (0x05000000u >> H700_P2_SECTION_SHIFT)

void h700_p2_build_table(uint32_t *table)
{
    uint32_t index;

    for (index = 0u; index < H700_P2_MMU_TABLE_ENTRIES; ++index)
        table[index] = H700_P2_DESC_FAULT;

    for (index = H700_P2_DRAM_FIRST; index < H700_P2_DRAM_LAST; ++index)
        table[index] = (index << H700_P2_SECTION_SHIFT) | H700_P2_DESC_DRAM;

    table[H700_P2_SOC_INDEX] =
        (H700_P2_SOC_INDEX << H700_P2_SECTION_SHIFT) | H700_P2_DESC_DEVICE;
    table[H700_P2_SDC0_INDEX] =
        (H700_P2_SDC0_INDEX << H700_P2_SECTION_SHIFT) | H700_P2_DESC_DEVICE;
    table[H700_P2_UART_INDEX] =
        (H700_P2_UART_INDEX << H700_P2_SECTION_SHIFT) | H700_P2_DESC_DEVICE;
}

uint32_t h700_p2_table_deviation_count(const uint32_t *table)
{
    uint32_t index;
    uint32_t expected;
    uint32_t deviations = 0u;

    for (index = 0u; index < H700_P2_MMU_TABLE_ENTRIES; ++index) {
        if (index >= H700_P2_DRAM_FIRST && index < H700_P2_DRAM_LAST)
            expected = (index << H700_P2_SECTION_SHIFT) | H700_P2_DESC_DRAM;
        else if (index == H700_P2_SOC_INDEX || index == H700_P2_SDC0_INDEX ||
                 index == H700_P2_UART_INDEX)
            expected = (index << H700_P2_SECTION_SHIFT) | H700_P2_DESC_DEVICE;
        else
            expected = H700_P2_DESC_FAULT;
        if (table[index] != expected)
            ++deviations;
    }
    return deviations;
}

#if defined(__arm__) && !defined(__aarch64__)

uint32_t h700_p2_enable_mmu(uint32_t table_base)
{
    uint32_t sctlr;

    __asm__ volatile("dsb sy" ::: "memory");
    __asm__ volatile("mcr p15, 0, %0, c2, c0, 2" :: "r"(0u) : "memory");          /* TTBCR = 0 */
    __asm__ volatile("mcr p15, 0, %0, c2, c0, 0" :: "r"(table_base) : "memory");  /* TTBR0 */
    __asm__ volatile("mcr p15, 0, %0, c3, c0, 0" :: "r"(0x55555555u) : "memory"); /* DACR: client */
    __asm__ volatile("dsb sy" ::: "memory");
    __asm__ volatile("isb sy" ::: "memory");

    __asm__ volatile("mrc p15, 0, %0, c1, c0, 0" : "=r"(sctlr));
    sctlr |= (1u << 0)    /* M  */
           | (1u << 2)    /* C  */
           | (1u << 12);  /* I  */
    __asm__ volatile("mcr p15, 0, %0, c1, c0, 0" :: "r"(sctlr) : "memory");
    __asm__ volatile("isb sy" ::: "memory");

    __asm__ volatile("mrc p15, 0, %0, c1, c0, 0" : "=r"(sctlr));
    return sctlr;
}

#endif /* __arm__ */
