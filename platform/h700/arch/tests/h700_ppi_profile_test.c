/*
 * Host regression for the RG34XX PPI profile.
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#include "../h700_ppi_profile.h"

#define CHECK(c, m) do { \
    if (!(c)) { fprintf(stderr, "FAIL: %s (line %d)\n", m, __LINE__); return 1; } \
} while (0)

int main(void)
{
    const struct h700_ppi_profile *profile = h700_ppi_profile_rg34xx();
    uint32_t ids[H700_PPI_ROLE_COUNT];
    struct h700_ppi_profile bad;

    CHECK(profile != 0 && strcmp(profile->name, "rg34xx") == 0, "profile name");
    CHECK(profile->dt_ppi[H700_PPI_SECURE_PHYSICAL] == 13u, "secure physical DT 13");
    CHECK(profile->dt_ppi[H700_PPI_NON_SECURE_PHYSICAL] == 14u, "non-secure physical DT 14");
    CHECK(profile->dt_ppi[H700_PPI_VIRTUAL] == 11u, "virtual DT 11");
    CHECK(profile->dt_ppi[H700_PPI_HYPERVISOR] == 10u, "hypervisor DT 10");
    CHECK(profile->dt_ppi[H700_PPI_MAINTENANCE] == 9u, "maintenance DT 9");

    CHECK(h700_ppi_profile_validate(profile, ids) == 1, "profile validates");
    CHECK(ids[H700_PPI_SECURE_PHYSICAL] == 29u, "secure physical ID 29");
    CHECK(ids[H700_PPI_NON_SECURE_PHYSICAL] == 30u, "non-secure physical ID 30");
    CHECK(ids[H700_PPI_VIRTUAL] == 27u, "virtual ID 27");
    CHECK(ids[H700_PPI_HYPERVISOR] == 26u, "hypervisor ID 26");
    CHECK(ids[H700_PPI_MAINTENANCE] == 25u, "maintenance ID 25");
    CHECK(h700_ppi_profile_validate(profile, 0) == 1, "ids_out may be NULL");

    CHECK(h700_ppi_dt_to_id(0u) == 16u, "DT 0 is ID 16");
    CHECK(h700_ppi_dt_to_id(15u) == 31u, "DT 15 is ID 31");
    CHECK(h700_ppi_dt_to_id(16u) == H700_PPI_INVALID, "DT 16 is outside the PPI range");

    bad = *profile;
    bad.dt_ppi[H700_PPI_MAINTENANCE] = 16u;
    CHECK(h700_ppi_profile_validate(&bad, ids) == 0, "out-of-range PPI rejected");

    bad = *profile;
    bad.dt_ppi[H700_PPI_MAINTENANCE] = 13u;
    CHECK(h700_ppi_profile_validate(&bad, ids) == 0, "duplicate PPI rejected");

    CHECK(h700_ppi_profile_validate(0, ids) == 0, "NULL profile rejected");

    CHECK(strcmp(h700_ppi_role_name(H700_PPI_VIRTUAL), "virtual") == 0, "virtual name");
    CHECK(strcmp(h700_ppi_role_name((enum h700_ppi_role)99), "unknown") == 0, "unknown name");

    printf("PASS: RG34XX PPI profile\n");
    return 0;
}