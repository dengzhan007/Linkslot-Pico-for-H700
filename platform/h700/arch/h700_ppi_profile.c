/*
 * See h700_ppi_profile.h.
 */
#include "h700_ppi_profile.h"

static const struct h700_ppi_profile g_rg34xx = {
    "rg34xx",
    {
        13u, /* secure physical timer */
        14u, /* non-secure physical timer */
        11u, /* virtual timer */
        10u, /* hypervisor timer */
        9u   /* GIC maintenance */
    }
};

uint32_t h700_ppi_dt_to_id(uint32_t dt_ppi)
{
    if (dt_ppi > H700_PPI_DT_MAX)
        return H700_PPI_INVALID;
    return H700_PPI_ID_BASE + dt_ppi;
}

int h700_ppi_profile_validate(const struct h700_ppi_profile *profile,
                              uint32_t ids_out[H700_PPI_ROLE_COUNT])
{
    unsigned index;
    unsigned other;

    if (profile == 0)
        return 0;
    for (index = 0u; index < (unsigned)H700_PPI_ROLE_COUNT; ++index) {
        uint32_t value = profile->dt_ppi[index];
        if (value > H700_PPI_DT_MAX)
            return 0;
        for (other = 0u; other < index; ++other) {
            if (profile->dt_ppi[other] == value)
                return 0;
        }
        if (ids_out != 0)
            ids_out[index] = h700_ppi_dt_to_id(value);
    }
    return 1;
}

const struct h700_ppi_profile *h700_ppi_profile_rg34xx(void)
{
    return &g_rg34xx;
}

const char *h700_ppi_role_name(enum h700_ppi_role role)
{
    switch (role) {
    case H700_PPI_SECURE_PHYSICAL:
        return "secure-physical";
    case H700_PPI_NON_SECURE_PHYSICAL:
        return "non-secure-physical";
    case H700_PPI_VIRTUAL:
        return "virtual";
    case H700_PPI_HYPERVISOR:
        return "hypervisor";
    case H700_PPI_MAINTENANCE:
        return "maintenance";
    case H700_PPI_ROLE_COUNT:
        break;
    }
    return "unknown";
}