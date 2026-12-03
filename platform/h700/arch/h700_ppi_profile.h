/*
 * RG34XX PPI profile: which GIC interrupt IDs the architected timer and the
 * maintenance interrupt use.
 *
 * Source: the hash-pinned inventory DTB (docs/h700-generic-timer-gic-evidence-20261129.md)
 * declares arm,armv8-timer with PPIs 13, 14, 11, 10 in binding order and a
 * maintenance PPI of 9. The device-tree PPI cell holds the PPI *number*; the
 * GIC interrupt ID is 16 + number (SGIs occupy 0..15).
 *
 * This is a description of the captured device tree, not silicon proof: a
 * board profile must still be confirmed before anything enables the IRQ.
 */
#ifndef H700_PPI_PROFILE_H
#define H700_PPI_PROFILE_H

#include <stdint.h>

#define H700_PPI_DT_MAX 15u
#define H700_PPI_ID_BASE 16u
#define H700_PPI_ID_MAX 31u
#define H700_PPI_INVALID 0xFFFFFFFFu

enum h700_ppi_role {
    H700_PPI_SECURE_PHYSICAL = 0,   /* DT 13 */
    H700_PPI_NON_SECURE_PHYSICAL,   /* DT 14 */
    H700_PPI_VIRTUAL,               /* DT 11 */
    H700_PPI_HYPERVISOR,            /* DT 10 */
    H700_PPI_MAINTENANCE,           /* DT 9  */
    H700_PPI_ROLE_COUNT
};

struct h700_ppi_profile {
    const char *name;
    uint32_t dt_ppi[H700_PPI_ROLE_COUNT];
};

/* DT PPI number -> GIC interrupt ID, or H700_PPI_INVALID when out of range. */
uint32_t h700_ppi_dt_to_id(uint32_t dt_ppi);

/*
 * Returns 1 when every entry is a PPI number (0..15) and no two roles share
 * one; ids_out (optional) receives the derived GIC interrupt IDs.
 */
int h700_ppi_profile_validate(const struct h700_ppi_profile *profile,
                              uint32_t ids_out[H700_PPI_ROLE_COUNT]);

/* The RG34XX profile captured from the inventory DTB. */
const struct h700_ppi_profile *h700_ppi_profile_rg34xx(void);

/* Stable role name for diagnostics. */
const char *h700_ppi_role_name(enum h700_ppi_role role);

#endif /* H700_PPI_PROFILE_H */