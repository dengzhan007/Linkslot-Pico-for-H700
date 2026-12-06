/*
 * Sunxi SD/MMC IDMAC descriptor layout.
 *
 * Every constant below is taken from a published source rather than inferred:
 *
 *   Linux drivers/mmc/host/sunxi-mmc.c (master)
 *     SDXC_REG_DMAC 0x80, SDXC_REG_DLBA 0x84, SDXC_REG_IDST 0x88
 *     SDXC_IDMAC_SOFT_RESET BIT(0), FIX_BURST BIT(1), IDMA_ON BIT(7),
 *     REFETCH_DES BIT(31)
 *     SDXC_IDMAC_DES0_DIC BIT(1), LD BIT(2), FD BIT(3), CH BIT(4),
 *     ER BIT(5), CES BIT(30), OWN BIT(31)
 *     struct sunxi_mmc_des { config; buf_size; buf_addr_ptr1; buf_addr_ptr2; }
 *     sun50i_a64_cfg: .idma_des_size_bits = 16, idma_des_shift unset (= 0)
 *
 *   arch/arm/include/asm/arch-sunxi/mmc.h + this tree's sunxi_mmc_regs.h
 *     GCTRL: DMA_ENABLE BIT(5), ACCESS_AHB BIT(31), DMA_RESET BIT(2)
 *
 * The H616 (sun50iw9) MMC IP reuses the sun50i_a64 configuration, so DLBA
 * takes a byte address (shift 0) and one descriptor covers at most 64 KiB.
 *
 * Scope: descriptor construction only. Nothing here enables DMA; the caller
 * must still satisfy the ownership gates before any silicon use.
 */
#ifndef H700_MMC_DMA_DESC_H
#define H700_MMC_DMA_DESC_H

#include <stdint.h>

#define H700_MMC_IDMAC_MAX_DESC_BYTES (1u << 16) /* idma_des_size_bits = 16 */
#define H700_MMC_IDMAC_DESC_BYTES     16u        /* four 32-bit words */
#define H700_MMC_IDMAC_ALIGNMENT      4u

/* DMAC (0x80) */
#define H700_MMC_IDMAC_SOFT_RESET  (1u << 0)
#define H700_MMC_IDMAC_FIX_BURST   (1u << 1)
#define H700_MMC_IDMAC_IDMA_ON     (1u << 7)
#define H700_MMC_IDMAC_REFETCH_DES (1u << 31)

/* descriptor config word */
#define H700_MMC_DES0_DIC (1u << 1)
#define H700_MMC_DES0_LD  (1u << 2)
#define H700_MMC_DES0_FD  (1u << 3)
#define H700_MMC_DES0_CH  (1u << 4)
#define H700_MMC_DES0_ER  (1u << 5)
#define H700_MMC_DES0_CES (1u << 30)
#define H700_MMC_DES0_OWN (1u << 31)

struct h700_mmc_dma_desc {
    uint32_t config;
    uint32_t buf_size;
    uint32_t buf_addr;
    uint32_t buf_addr2;
};

/*
 * Fill `count` chained descriptors covering `length` bytes at `address`.
 *
 * Returns the number of descriptors written, or 0 when the request cannot be
 * represented: zero length, an unaligned address, a length that is not a whole
 * number of 512-byte blocks, or more descriptors than `count` allows.
 *
 * chained == 1 marks CH on every entry plus FD on the first and LD on the last,
 * which is what the controller expects for a multi-descriptor transfer.
 */
static inline uint32_t h700_mmc_dma_desc_build(
    struct h700_mmc_dma_desc *desc,
    uint32_t count,
    uint32_t address,
    uint32_t length,
    int chained)
{
    uint32_t written = 0u;
    uint32_t offset = 0u;

    if (desc == 0 || count == 0u || length == 0u || address == 0u)
        return 0u;
    if ((address & (H700_MMC_IDMAC_ALIGNMENT - 1u)) != 0u)
        return 0u;
    if ((length % 512u) != 0u)
        return 0u;

    while (offset < length && written < count) {
        uint32_t chunk = length - offset;

        if (chunk > H700_MMC_IDMAC_MAX_DESC_BYTES)
            chunk = H700_MMC_IDMAC_MAX_DESC_BYTES;

        desc[written].config = H700_MMC_DES0_OWN;
        if (chained)
            desc[written].config |= H700_MMC_DES0_CH | H700_MMC_DES0_DIC;
        if (written == 0u)
            desc[written].config |= H700_MMC_DES0_FD;
        desc[written].buf_size = chunk;
        desc[written].buf_addr = address + offset;
        desc[written].buf_addr2 = 0u;

        offset += chunk;
        ++written;
    }

    if (offset != length)
        return 0u; /* did not fit in the supplied chain */

    desc[written - 1u].config |= H700_MMC_DES0_LD;
    return written;
}

#endif /* H700_MMC_DMA_DESC_H */
