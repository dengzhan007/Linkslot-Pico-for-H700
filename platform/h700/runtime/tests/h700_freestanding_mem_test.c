/*
 * Host regression for the freestanding memory primitives.
 *
 * The test never calls the C library's memset/memcpy: on a hosted target those
 * names would resolve to this object's aliases, and GCC can rewrite a byte loop
 * into a call to memset, which would then recurse into itself. Build this test
 * with -fno-builtin and compare bytes by hand.
 */
#include <stdio.h>

#include "../h700_freestanding_mem.h"

static int failures;

static void check(int condition, const char *message)
{
    if (!condition) {
        printf("FAIL: %s\n", message);
        ++failures;
    }
}

int main(void)
{
    unsigned char buffer[16];
    unsigned char source[16];
    unsigned int index;
    int equal;

    for (index = 0; index < sizeof(buffer); ++index)
        buffer[index] = 0xff;
    check(h700_memset(buffer, 0, sizeof(buffer)) == buffer, "memset return value");
    for (index = 0; index < sizeof(buffer); ++index)
        check(buffer[index] == 0, "memset clears every byte");

    for (index = 0; index < sizeof(source); ++index)
        source[index] = (unsigned char)(index * 7u + 1u);
    h700_memset(buffer, 0xaa, sizeof(buffer));
    check(h700_memcpy(buffer, source, sizeof(buffer)) == buffer, "memcpy return value");
    equal = 1;
    for (index = 0; index < sizeof(buffer); ++index) {
        if (buffer[index] != source[index])
            equal = 0;
    }
    check(equal, "memcpy copies every byte");

    h700_memset(buffer, 0x5a, 4);
    check(buffer[0] == 0x5a && buffer[3] == 0x5a, "memset honours its length");
    check(h700_memset(buffer, 0, 0) == buffer, "zero-length memset");
    check(h700_memcpy(buffer, source, 0) == buffer, "zero-length memcpy");

    if (failures != 0) {
        printf("%d check(s) failed\n", failures);
        return 1;
    }
    printf("PASS: freestanding memory primitives\n");
    return 0;
}