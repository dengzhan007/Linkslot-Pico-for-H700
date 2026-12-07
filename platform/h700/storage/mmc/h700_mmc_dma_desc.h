/*
 * Sunxi SD/MMC IDMAC descriptor construction.
 *
 * WARNING (T6, 2026-12-07): the device runs the Allwinner vendor driver
 * (DRIVER_RIVISION "v3.35 2019-12-11 14:29"), whose IDMAC uses
 * SDXC_IDMAC_* / SUNXI_DES_SIZE_SDMMC* rather than the mainline
 * sun50i_a64_cfg contract recorded below. This header therefore describes
 * the mainline variant only; it is NOT a verified description of the
 * controller programming the device firmware uses. DMA stays disabled.
 *
 * PROVENANCE (recorded 2026-12-07; see
 * docs/h700-idmac-descriptor-contract-20261207.md):
 *
 *   Linux drivers/mmc/host/sunxi-mmc.c at commit
 *   007722b8211f7b34fdf21b1e6a9c32497633ea29
 *   (sha256 8ee3aa865e3e5d67d885015ff09cca5db21f26bf6f81065d80d07f21dab930f1)
 *
 *     sunxi_mmc_init_idma_des() lines 358-395:
 *       config    = CH | OWN | DIC           (every descriptor)
 *       buf_size  = length; 0 encodes max_len (1 << idma_des_size_bits)
 *       buf_addr_ptr1 = buffer_dma >> idma_des_shift
 *       buf_addr_ptr2 = next_descriptor_dma >> idma_des_shift
 *       first     |= FD
 *       last      |= LD | ER;  last &= ~DIC;  last.buf_addr_ptr2 = 0
 *       wmb()     after the chain is written
 *
 *     sun50i_h616_cfg (lines 1195-1201): idma_des_size_bits = 16,
 *       idma_des_shift = 2
 *     sun50i_a64_cfg  (lines 1180-1186): idma_des_size_bits = 16,
 *       idma_des_shift unset (= 0)
 *
 *   DLBA (0x84) is likewise written as descriptor_base >> idma_des_shift
 *   (line 347).
 *
 * This corrects the earlier draft, which assumed the A64 shift of 0 for
 * H616 and left buf_addr_ptr2 cleared on every entry.
 *
 * SCOPE AND STANDING GATES
 *
 * The H700 (sun50iw9) is treated as H616-family here, not as a matched
 * device: the stock Linux 4.9.170 #19 sunxi-mmc source and its
 * sunxi_mmc_cfg have not been recovered. The shift is therefore an explicit
 * argument -- there is deliberately no default -- and every caller must
 * state which configuration it encodes.
 *
 * Nothing in this header enables DMA. h700_mmc_dma_guard and the memory
 * ownership gates still decide whether silicon may use a descriptor chain
 * at all, and H700_MEMORY_LAYOUT_APPROVED and
 * payload_execution_authorized remain false.
 */
#ifndef H700_MMC_DMA_DESC_H
#define H700_MMC_DMA_DESC_H

#include <stdint.h>

#define H700_MMC_IDMAC_DESC_BYTES     16u        /* four 32-bit words */
#define H700_MMC_IDMAC_ALIGNMENT      4u
#define H700_MMC_IDMAC_MAX_SHIFT      12u

/* idma_des_size_bits = 16 -> one descriptor covers at most 64 KiB. */
#define H700_MMC_IDMAC_MAX_DESC_BYTES (1u << 16)

/* idma_des_shift values from the two published configurations. */
#define H700_MMC_IDMAC_SHIFT_A64   0u
#define H700_MMC_IDMAC_SHIFT_H616  2u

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
    uint32_t buf_addr_ptr1;   /* buffer address, already shifted */
    uint32_t buf_addr_ptr2;   /* next descriptor address, already shifted */
};

/*
 * Number of descriptors a transfer needs, or 0 when the request cannot be
 * represented (zero length or not a whole number of 512-byte blocks).
 */
static inline uint32_t h700_mmc_dma_desc_count(uint32_t length)
{
    uint32_t count;

    if (length == 0u || (length % 512u) != 0u)
        return 0u;

    count = length / H700_MMC_IDMAC_MAX_DESC_BYTES;
    if ((length % H700_MMC_IDMAC_MAX_DESC_BYTES) != 0u)
        ++count;
    return count;
}

/*
 * Fill `count` chained descriptors covering `length` bytes at `address`.
 *
 * `descriptor_base` is the physical address of desc[0]: it is what the
 * controller needs for buf_addr_ptr2, so the chain is self-describing.
 * `shift` must match the controller configuration (A64 0, H616 2) and both
 * addresses must be aligned to it.
 *
 * Returns the number of descriptors written, or 0 when the request cannot
 * be represented: bad pointers, zero or non-block length, a shift the
 * hardware cannot encode, misaligned addresses, or a chain that does not
 * fit. Nothing is written when 0 is returned, so a rejected build never
 * leaves a half-valid chain behind.
 */
static inline uint32_t h700_mmc_dma_desc_build(
    struct h700_mmc_dma_desc *desc,
    uint32_t count,
    uint32_t descriptor_base,
    uint32_t address,
    uint32_t length,
    uint32_t shift)
{
    uint32_t needed;
    uint32_t written;
    uint32_t offset = 0u;
    uint32_t mask;

    if (desc == 0 || count == 0u)
        return 0u;
    if (shift > H700_MMC_IDMAC_MAX_SHIFT)
        return 0u;
    if (length == 0u || (length % 512u) != 0u)
        return 0u;

    mask = (1u << shift) - 1u;
    if (((address & mask) != 0u) || ((descriptor_base & mask) != 0u))
        return 0u;

    needed = h700_mmc_dma_desc_count(length);
    if (needed == 0u || needed > count)
        return 0u;

    for (written = 0u; written < needed; ++written) {
        uint32_t chunk = length - offset;

        if (chunk > H700_MMC_IDMAC_MAX_DESC_BYTES)
            chunk = H700_MMC_IDMAC_MAX_DESC_BYTES;

        desc[written].config =
            H700_MMC_DES0_CH | H700_MMC_DES0_OWN | H700_MMC_DES0_DIC;
        /* 0 encodes max_len, exactly as the driver does. */
        desc[written].buf_size =
            (chunk == H700_MMC_IDMAC_MAX_DESC_BYTES) ? 0u : chunk;
        desc[written].buf_addr_ptr1 = (address + offset) >> shift;
        desc[written].buf_addr_ptr2 =
            (descriptor_base + (written + 1u) * H700_MMC_IDMAC_DESC_BYTES) >> shift;

        offset += chunk;
    }

    desc[0].config |= H700_MMC_DES0_FD;

    desc[needed - 1u].config |= H700_MMC_DES0_LD | H700_MMC_DES0_ER;
    desc[needed - 1u].config &= ~H700_MMC_DES0_DIC;
    desc[needed - 1u].buf_addr_ptr2 = 0u;

    return needed;
}

/* DLBA (0x84) value for a descriptor base address. */
static inline uint32_t h700_mmc_dma_desc_base_register(
    uint32_t descriptor_base,
    uint32_t shift)
{
    if (shift > H700_MMC_IDMAC_MAX_SHIFT)
        return 0u;
    if ((descriptor_base & ((1u << shift) - 1u)) != 0u)
        return 0u;
    return descriptor_base >> shift;
}

/*
 * Write barrier between publishing the chain and setting IDMA_ON. The
 * driver does this with wmb(); a store to the controller register may not
 * pass the descriptor stores.
 */
static inline void h700_mmc_dma_desc_fence(void)
{
#if defined(__arm__) || defined(__aarch64__)
    __asm__ volatile("dsb sy" ::: "memory");
#else
    __sync_synchronize();
#endif
}

#endif /* H700_MMC_DMA_DESC_H */
