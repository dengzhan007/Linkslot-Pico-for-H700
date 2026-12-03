/*
 * See h700_vector_base.h.
 */
#include "h700_vector_base.h"

#if defined(__arm__) && !defined(__aarch64__)

enum h700_vector_base_result h700_vector_base_install(uint32_t base)
{
    if (base == 0u || (base & (H700_VECTOR_BASE_ALIGNMENT - 1u)) != 0u)
        return H700_VECTOR_BASE_EINVAL;
    __asm__ volatile("mcr p15, 0, %0, c12, c0, 0" : : "r"(base) : "memory");
    return H700_VECTOR_BASE_OK;
}

uint32_t h700_vector_base_read(void)
{
    uint32_t value;
    __asm__ volatile("mrc p15, 0, %0, c12, c0, 0" : "=r"(value));
    return value;
}

#else

enum h700_vector_base_result h700_vector_base_install(uint32_t base)
{
    if (base == 0u || (base & (H700_VECTOR_BASE_ALIGNMENT - 1u)) != 0u)
        return H700_VECTOR_BASE_EINVAL;
    return H700_VECTOR_BASE_ENOTSUP;
}

uint32_t h700_vector_base_read(void)
{
    return 0u;
}

#endif