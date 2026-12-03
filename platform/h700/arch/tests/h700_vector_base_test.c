/*
 * Host regression for the VBAR contract (validation only; no privileged write).
 */
#include <stdio.h>
#include <stdint.h>

#include "../h700_vector_base.h"

#define CHECK(c, m) do { \
    if (!(c)) { fprintf(stderr, "FAIL: %s (line %d)\n", m, __LINE__); return 1; } \
} while (0)

int main(void)
{
    CHECK(h700_vector_base_install(0u) == H700_VECTOR_BASE_EINVAL, "zero base rejected");
    CHECK(h700_vector_base_install(0x4a000010u) == H700_VECTOR_BASE_EINVAL, "16-byte base rejected");
    CHECK(h700_vector_base_install(0x4a000020u) == H700_VECTOR_BASE_ENOTSUP,
          "aligned base reaches the platform branch");
    CHECK(h700_vector_base_read() == 0u, "read is inert off AArch32");
    CHECK(H700_VECTOR_BASE_ALIGNMENT == 32u, "alignment constant");
    printf("PASS: VBAR contract\n");
    return 0;
}