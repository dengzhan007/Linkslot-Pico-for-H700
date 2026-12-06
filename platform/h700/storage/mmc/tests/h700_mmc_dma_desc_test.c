/*
 * Host test for the IDMAC descriptor builder.
 *
 * Contract only: field encoding, chunking at 64 KiB, first/last flags and the
 * rejection paths. No controller, no card, no DMA enable.
 */
#include <stdio.h>

#include "../h700_mmc_dma_desc.h"

static int failures;

static void check(int condition, const char *message)
{
    if (!condition) {
        printf("FAIL: %s\n", message);
        ++failures;
    }
}

static void test_single_descriptor(void)
{
    struct h700_mmc_dma_desc d[4];
    uint32_t n = h700_mmc_dma_desc_build(d, 4u, 0x7f000000u, 512u, 0);

    check(n == 1u, "single block uses one descriptor");
    check(d[0].buf_size == 512u, "single block size");
    check(d[0].buf_addr == 0x7f000000u, "single block address");
    check(d[0].buf_addr2 == 0u, "second address stays zero");
    check((d[0].config & H700_MMC_DES0_OWN) != 0u, "owner bit is set for IDMA");
    check((d[0].config & H700_MMC_DES0_FD) != 0u, "first descriptor flag");
    check((d[0].config & H700_MMC_DES0_LD) != 0u, "last descriptor flag");
    check((d[0].config & H700_MMC_DES0_CH) == 0u, "unchained build sets no chain bit");
}

static void test_chained_chunks(void)
{
    struct h700_mmc_dma_desc d[4];
    /* 128 KiB must split into two 64 KiB descriptors. */
    uint32_t n = h700_mmc_dma_desc_build(d, 4u, 0x7f000000u, 131072u, 1);

    check(n == 2u, "128 KiB splits into two descriptors");
    check(d[0].buf_size == 65536u && d[1].buf_size == 65536u, "each chunk is 64 KiB");
    check(d[0].buf_addr == 0x7f000000u, "first chunk address");
    check(d[1].buf_addr == 0x7f010000u, "second chunk address follows the first");
    check((d[0].config & (H700_MMC_DES0_CH | H700_MMC_DES0_DIC)) ==
              (H700_MMC_DES0_CH | H700_MMC_DES0_DIC),
          "chained entries set CH and DIC");
    check((d[0].config & H700_MMC_DES0_FD) != 0u, "first entry carries FD");
    check((d[0].config & H700_MMC_DES0_LD) == 0u, "first entry is not last");
    check((d[1].config & H700_MMC_DES0_FD) == 0u, "second entry carries no FD");
    check((d[1].config & H700_MMC_DES0_LD) != 0u, "second entry carries LD");
}

static void test_rejections(void)
{
    struct h700_mmc_dma_desc d[4];

    check(h700_mmc_dma_desc_build(d, 4u, 0x7f000000u, 0u, 1) == 0u,
          "zero length is rejected");
    check(h700_mmc_dma_desc_build(d, 4u, 0x7f000002u, 512u, 1) == 0u,
          "unaligned address is rejected");
    check(h700_mmc_dma_desc_build(d, 4u, 0x7f000000u, 700u, 1) == 0u,
          "length that is not a whole number of blocks is rejected");
    check(h700_mmc_dma_desc_build(d, 1u, 0x7f000000u, 131072u, 1) == 0u,
          "a chain that does not fit is rejected instead of truncated");
    check(h700_mmc_dma_desc_build(0, 4u, 0x7f000000u, 512u, 1) == 0u,
          "null descriptor array is rejected");
}

int main(void)
{
    test_single_descriptor();
    test_chained_chunks();
    test_rejections();

    if (failures != 0) {
        printf("%d failure(s)\n", failures);
        return 1;
    }
    printf("h700_mmc_dma_desc: all checks passed\n");
    return 0;
}
