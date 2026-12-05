/*
 * ARM EABI runtime helpers the compiler assumes exist.
 *
 * A struct assignment such as `*d = cur;` is lowered to `bl __aeabi_memcpy`,
 * and a 64-bit variable shift to `__aeabi_llsl`. The shim links with -nostdlib,
 * and the only implementation in this tree lives in the U-Boot SPL source that
 * the shim does not build. With -Wl,--noinhibit-exec the link still produced an
 * image, so on silicon those calls landed nowhere: fat_opendir's copy never
 * happened, the walker read stack garbage and stopped before its first sector
 * read (SHIM_DIR_TOTALCLUS=0xe8fd9fff against a correct 0x3fd8 in the volume).
 *
 * The build now fails on any undefined symbol, so this file has to cover
 * everything the image actually references.
 *
 * Everything here is written with plain 32-bit operations and byte loops: a
 * helper that calls memcpy() would be lowered back into itself on this ABI.
 */
#include <stddef.h>

/* These are only referenced by compiler-generated libcalls, which LTO cannot
 * see; keep the definitions alive regardless. */
#pragma clang attribute push (__attribute__((used)), apply_to = function)

void __aeabi_memcpy(void *destination, const void *source, size_t length)
{
    unsigned char *out = (unsigned char *)destination;
    const unsigned char *in = (const unsigned char *)source;

    while (length-- != 0u)
        *out++ = *in++;
}

void __aeabi_memcpy4(void *destination, const void *source, size_t length)
{
    __aeabi_memcpy(destination, source, length);
}

void __aeabi_memcpy8(void *destination, const void *source, size_t length)
{
    __aeabi_memcpy(destination, source, length);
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
    unsigned char *out = (unsigned char *)destination;

    while (length-- != 0u)
        *out++ = (unsigned char)value;
}

void __aeabi_memset4(void *destination, size_t length, int value)
{
    __aeabi_memset(destination, length, value);
}

void __aeabi_memset8(void *destination, size_t length, int value)
{
    __aeabi_memset(destination, length, value);
}

void __aeabi_memclr(void *destination, size_t length)
{
    __aeabi_memset(destination, length, 0);
}

void __aeabi_memclr4(void *destination, size_t length)
{
    __aeabi_memset(destination, length, 0);
}

void __aeabi_memclr8(void *destination, size_t length)
{
    __aeabi_memset(destination, length, 0);
}

/* ---- 64-bit shifts ---- */
/* RTABI: value in r0:r1, shift in r2, result in r0:r1. */

unsigned long long __aeabi_llsl(unsigned long long value, int shift)
{
    unsigned int low = (unsigned int)value;
    unsigned int high = (unsigned int)(value >> 32);
    unsigned int out_low;
    unsigned int out_high;

    if (shift <= 0)
        return value;
    if (shift >= 32) {
        out_high = low << (shift - 32);
        out_low = 0u;
    } else {
        out_high = (high << shift) | (low >> (32 - shift));
        out_low = low << shift;
    }
    return ((unsigned long long)out_high << 32) | (unsigned long long)out_low;
}

unsigned long long __aeabi_llsr(unsigned long long value, int shift)
{
    unsigned int low = (unsigned int)value;
    unsigned int high = (unsigned int)(value >> 32);
    unsigned int out_low;
    unsigned int out_high;

    if (shift <= 0)
        return value;
    if (shift >= 32) {
        out_low = high >> (shift - 32);
        out_high = 0u;
    } else {
        out_low = (low >> shift) | (high << (32 - shift));
        out_high = high >> shift;
    }
    return ((unsigned long long)out_high << 32) | (unsigned long long)out_low;
}

long long __aeabi_lasr(long long value, int shift)
{
    unsigned int low = (unsigned int)value;
    unsigned int high = (unsigned int)((unsigned long long)value >> 32);
    unsigned int out_low;
    unsigned int out_high;

    if (shift <= 0)
        return value;
    if (shift >= 32) {
        unsigned int sign = (high & 0x80000000u) ? 0xffffffffu : 0u;
        int rest = shift - 32;

        out_low = rest == 0 ? high : (high >> rest) | (sign << (32 - rest));
        out_high = sign;
    } else {
        out_low = (low >> shift) | (high << (32 - shift));
        out_high = (high >> shift) | (((high & 0x80000000u) ? 0xffffffffu : 0u) << (32 - shift));
    }
    return ((long long)(((unsigned long long)out_high << 32) | (unsigned long long)out_low));
}

void __aeabi_unwind_cpp_pr0(void)
{
}

void __aeabi_unwind_cpp_pr1(void)
{
}

#pragma clang attribute pop
