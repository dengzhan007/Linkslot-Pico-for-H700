/*
 * Host test for the IDMAC descriptor builder.
 *
 * Every expected value below is a literal derived by hand from
 * sunxi_mmc_init_idma_des() (Linux 007722b8211f7b34fdf21b1e6a9c32497633ea29,
 * lines 358-395) and the H616 configuration (idma_des_size_bits = 16,
 * idma_des_shift = 2, lines 1195-1201). The test never recomputes an
 * expectation with the builder's own arithmetic, so a change in the builder
 * cannot silently change the expected bytes.
 *
 * Bit layout used below:
 *   OWN 0x80000000  CES 0x40000000  ER 0x20  CH 0x10  FD 0x8  LD 0x4  DIC 0x2
 *
 * Contract only: no controller, no card, no DMA enable.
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

static void check_u32(uint32_t actual, uint32_t expected, const char *message)
{
    if (actual != expected) {
        printf("FAIL: %s (expected 0x%08x, got 0x%08x)\n",
               message, (unsigned)expected, (unsigned)actual);
        ++failures;
    }
}

/*
 * H616, one 512-byte block at 0x7e000000, chain at 0x7f000000.
 *   config = OWN|CH|DIC|FD|LD|ER, then DIC cleared on the last entry
 *          = 0x80000000|0x10|0x8|0x4|0x20 = 0x8000003c
 *   buf_addr_ptr1 = 0x7e000000 >> 2 = 0x1f800000
 */
static void test_h616_single_block(void)
{
    struct h700_mmc_dma_desc d[2];
    uint32_t n = h700_mmc_dma_desc_build(
        d, 2u, 0x7f000000u, 0x7e000000u, 512u, H700_MMC_IDMAC_SHIFT_H616);

    check(n == 1u, "H616: single block uses one descriptor");
    check_u32(d[0].config, 0x8000003cu, "H616: single block config");
    check_u32(d[0].buf_size, 512u, "H616: single block size");
    check_u32(d[0].buf_addr_ptr1, 0x1f800000u, "H616: shifted buffer address");
    check_u32(d[0].buf_addr_ptr2, 0u, "H616: last entry clears the next pointer");
}

/*
 * H616, 128 KiB at 0x7e000000, chain at 0x7f000000: two 64 KiB entries.
 *   d0 config = OWN|CH|DIC|FD              = 0x8000001a
 *   d0 buf_size = 0 (encodes 65536)
 *   d0 next = (0x7f000000 + 16) >> 2       = 0x1fc00004
 *   d1 config = OWN|CH|LD|ER (DIC cleared) = 0x80000034
 *   d1 buf_addr_ptr1 = 0x7e010000 >> 2     = 0x1f804000
 */
static void test_h616_chained_chunks(void)
{
    struct h700_mmc_dma_desc d[4];
    uint32_t n = h700_mmc_dma_desc_build(
        d, 4u, 0x7f000000u, 0x7e000000u, 131072u, H700_MMC_IDMAC_SHIFT_H616);

    check(n == 2u, "H616: 128 KiB splits into two descriptors");

    check_u32(d[0].config, 0x8000001au, "H616: first entry config");
    check_u32(d[0].buf_size, 0u, "H616: 64 KiB encodes as zero");
    check_u32(d[0].buf_addr_ptr1, 0x1f800000u, "H616: first entry buffer address");
    check_u32(d[0].buf_addr_ptr2, 0x1fc00004u, "H616: first entry next descriptor");

    check_u32(d[1].config, 0x80000034u, "H616: last entry config");
    check_u32(d[1].buf_size, 0u, "H616: second 64 KiB encodes as zero");
    check_u32(d[1].buf_addr_ptr1, 0x1f804000u, "H616: second entry buffer address");
    check_u32(d[1].buf_addr_ptr2, 0u, "H616: last entry next pointer");
}

/*
 * A64 shift of 0: addresses stay raw and a short final chunk keeps its
 * length. 128 KiB + 512 B at 0x7e000000, chain at 0x7f000000.
 *   d2 config = OWN|CH|FD? no -- FD only on d0; d2 = OWN|CH|LD|ER = 0x80000034
 */
static void test_a64_shift_zero_with_short_tail(void)
{
    struct h700_mmc_dma_desc d[4];
    uint32_t n = h700_mmc_dma_desc_build(
        d, 4u, 0x7f000000u, 0x7e000000u, 131584u, H700_MMC_IDMAC_SHIFT_A64);

    check(n == 3u, "A64: 128 KiB + 512 B uses three descriptors");

    check_u32(d[0].config, 0x8000001au, "A64: first entry config");
    check_u32(d[0].buf_size, 0u, "A64: first 64 KiB encodes as zero");
    check_u32(d[0].buf_addr_ptr1, 0x7e000000u, "A64: raw buffer address");
    check_u32(d[0].buf_addr_ptr2, 0x7f000010u, "A64: raw next descriptor");

    /* middle entry: OWN|CH|DIC, no FD and no LD = 0x80000012 */
    check_u32(d[1].config, 0x80000012u, "A64: middle entry keeps DIC");
    check_u32(d[1].buf_addr_ptr1, 0x7e010000u, "A64: middle entry address");
    check_u32(d[1].buf_addr_ptr2, 0x7f000020u, "A64: middle entry next pointer");

    check_u32(d[2].config, 0x80000034u, "A64: last entry config");
    check_u32(d[2].buf_size, 512u, "A64: short tail keeps its length");
    check_u32(d[2].buf_addr_ptr1, 0x7e020000u, "A64: tail address");
    check_u32(d[2].buf_addr_ptr2, 0u, "A64: tail clears the next pointer");
}

/* DLBA takes the same shift as the descriptor fields. */
static void test_dlba_encoding(void)
{
    check_u32(h700_mmc_dma_desc_base_register(0x7f000000u, H700_MMC_IDMAC_SHIFT_H616),
              0x1fc00000u, "H616: DLBA is the shifted descriptor base");
    check_u32(h700_mmc_dma_desc_base_register(0x7f000000u, H700_MMC_IDMAC_SHIFT_A64),
              0x7f000000u, "A64: DLBA stays raw");
    check_u32(h700_mmc_dma_desc_base_register(0x7f000002u, H700_MMC_IDMAC_SHIFT_H616),
              0u, "H616: misaligned DLBA is rejected");
}

static void test_rejections(void)
{
    struct h700_mmc_dma_desc d[4];

    check(h700_mmc_dma_desc_build(d, 4u, 0x7f000000u, 0x7e000000u, 0u,
                                  H700_MMC_IDMAC_SHIFT_H616) == 0u,
          "zero length is rejected");
    check(h700_mmc_dma_desc_build(d, 4u, 0x7f000000u, 0x7e000000u, 700u,
                                  H700_MMC_IDMAC_SHIFT_H616) == 0u,
          "length that is not a whole number of blocks is rejected");
    check(h700_mmc_dma_desc_build(d, 4u, 0x7f000000u, 0x7e000002u, 512u,
                                  H700_MMC_IDMAC_SHIFT_H616) == 0u,
          "H616: misaligned buffer address is rejected");
    check(h700_mmc_dma_desc_build(d, 4u, 0x7f000002u, 0x7e000000u, 512u,
                                  H700_MMC_IDMAC_SHIFT_H616) == 0u,
          "H616: misaligned descriptor base is rejected");
    check(h700_mmc_dma_desc_build(d, 4u, 0x7f000000u, 0x7e000002u, 512u,
                                  H700_MMC_IDMAC_SHIFT_A64) != 0u,
          "A64: the same address is legal without a shift");
    check(h700_mmc_dma_desc_build(d, 1u, 0x7f000000u, 0x7e000000u, 131072u,
                                  H700_MMC_IDMAC_SHIFT_H616) == 0u,
          "a chain that does not fit is rejected instead of truncated");
    check(h700_mmc_dma_desc_build(d, 4u, 0x7f000000u, 0x7e000000u, 512u, 13u) == 0u,
          "a shift the hardware cannot encode is rejected");
    check(h700_mmc_dma_desc_build(0, 4u, 0x7f000000u, 0x7e000000u, 512u,
                                  H700_MMC_IDMAC_SHIFT_H616) == 0u,
          "null descriptor array is rejected");
}

/* A rejected build must not touch the caller's descriptors. */
static void test_no_partial_write(void)
{
    struct h700_mmc_dma_desc d[2];
    uint32_t i;

    for (i = 0u; i < 2u; ++i) {
        d[i].config = 0xdeadbeefu;
        d[i].buf_size = 0xdeadbeefu;
        d[i].buf_addr_ptr1 = 0xdeadbeefu;
        d[i].buf_addr_ptr2 = 0xdeadbeefu;
    }

    check(h700_mmc_dma_desc_build(d, 1u, 0x7f000000u, 0x7e000000u, 131072u,
                                  H700_MMC_IDMAC_SHIFT_H616) == 0u,
          "short chain is rejected");
    check_u32(d[0].config, 0xdeadbeefu, "rejected build leaves config untouched");
    check_u32(d[0].buf_addr_ptr2, 0xdeadbeefu,
              "rejected build leaves the next pointer untouched");
}

/* Descriptor count is part of the contract, including the 1-block minimum. */
static void test_descriptor_count(void)
{
    check(h700_mmc_dma_desc_count(512u) == 1u, "one block needs one descriptor");
    check(h700_mmc_dma_desc_count(65536u) == 1u, "64 KiB needs one descriptor");
    check(h700_mmc_dma_desc_count(65536u + 512u) == 2u,
          "64 KiB + one block needs two descriptors");
    check(h700_mmc_dma_desc_count(4u * 1024u * 1024u) == 64u,
          "4 MiB needs 64 descriptors");
    check(h700_mmc_dma_desc_count(0u) == 0u, "zero length has no descriptor count");
    check(h700_mmc_dma_desc_count(513u) == 0u, "partial block has no descriptor count");
}

int main(void)
{
    test_h616_single_block();
    test_h616_chained_chunks();
    test_a64_shift_zero_with_short_tail();
    test_dlba_encoding();
    test_rejections();
    test_no_partial_write();
    test_descriptor_count();

    if (failures != 0) {
        printf("%d failure(s)\n", failures);
        return 1;
    }
    printf("h700_mmc_dma_desc: all checks passed\n");
    return 0;
}
