#include "h700_freestanding_mem.h"

void *h700_memset(void *destination, int value, size_t length)
{
    unsigned char *bytes = (unsigned char *)destination;
    size_t index;

    for (index = 0; index < length; ++index)
        bytes[index] = (unsigned char)value;
    return destination;
}

void *h700_memcpy(void *destination, const void *source, size_t length)
{
    unsigned char *to = (unsigned char *)destination;
    const unsigned char *from = (const unsigned char *)source;
    size_t index;

    for (index = 0; index < length; ++index)
        to[index] = from[index];
    return destination;
}

/* Aliases the C library expects; used only by this freestanding link. */
void *memset(void *destination, int value, size_t length)
{
    return h700_memset(destination, value, length);
}

void *memcpy(void *destination, const void *source, size_t length)
{
    return h700_memcpy(destination, source, length);
}