/*
 * ARM EABI runtime helpers the compiler assumes exist.
 *
 * A struct assignment such as `*d = cur;` is lowered to `bl __aeabi_memcpy`
 * (and zeroing to `__aeabi_memclr`/`__aeabi_memset`). The shim links with
 * -nostdlib, and the only implementation in this tree lives in the U-Boot SPL
 * source, which the shim does not build. The result on silicon was a struct
 * copy that never happened: fat_opendir's caller kept stack garbage, so the
 * directory walker saw cluster 0 and a bogus total_clusters and stopped before
 * reading a single sector.
 *
 * These wrappers forward to the freestanding memcpy/memset the image already
 * links, so there is one implementation of the actual copy.
 */
#include <stddef.h>

void *memcpy(void *destination, const void *source, size_t length);
void *memset(void *destination, int value, size_t length);

void __aeabi_memcpy(void *destination, const void *source, size_t length)
{
    (void)memcpy(destination, source, length);
}

void __aeabi_memcpy4(void *destination, const void *source, size_t length)
{
    (void)memcpy(destination, source, length);
}

void __aeabi_memcpy8(void *destination, const void *source, size_t length)
{
    (void)memcpy(destination, source, length);
}

void __aeabi_memmove(void *destination, const void *source, size_t length)
{
    unsigned char *out = (unsigned char *)destination;
    const unsigned char *in = (const unsigned char *)source;

    if (out < in) {
        while (length-- != 0u)
            *out++ = *in++;
    } else if (out > in) {
        out += length;
        in += length;
        while (length-- != 0u)
            *--out = *--in;
    }
}

void __aeabi_memset(void *destination, size_t length, int value)
{
    (void)memset(destination, value, length);
}

void __aeabi_memset4(void *destination, size_t length, int value)
{
    (void)memset(destination, value, length);
}

void __aeabi_memset8(void *destination, size_t length, int value)
{
    (void)memset(destination, value, length);
}

void __aeabi_memclr(void *destination, size_t length)
{
    (void)memset(destination, 0, length);
}

void __aeabi_memclr4(void *destination, size_t length)
{
    (void)memset(destination, 0, length);
}

void __aeabi_memclr8(void *destination, size_t length)
{
    (void)memset(destination, 0, length);
}

void __aeabi_unwind_cpp_pr0(void)
{
}

void __aeabi_unwind_cpp_pr1(void)
{
}
