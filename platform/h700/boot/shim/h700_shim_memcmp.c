/*
 * memcmp for the P4 shim image only.
 *
 * The FAT reader compares on-disk structures with memcmp, and the shim links
 * without a C library. This lives beside the shim instead of in
 * h700_freestanding_mem.c so the LK link, which may already provide memcmp,
 * cannot end up with two definitions.
 */
#include <stddef.h>

int memcmp(const void *left, const void *right, size_t length)
{
    const unsigned char *a = (const unsigned char *)left;
    const unsigned char *b = (const unsigned char *)right;
    size_t index;

    for (index = 0u; index < length; ++index) {
        if (a[index] != b[index])
            return (int)a[index] - (int)b[index];
    }
    return 0;
}