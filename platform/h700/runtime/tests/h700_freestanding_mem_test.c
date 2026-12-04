/* Host regression for the freestanding memory primitives. */
#include <stdio.h>
#include <string.h>

#include "../h700_freestanding_mem.h"

int main(void)
{
    unsigned char buffer[16];
    unsigned char source[16];
    unsigned int index;

    memset(buffer, 0xff, sizeof(buffer));
    h700_memset(buffer, 0, sizeof(buffer));
    for (index = 0; index < sizeof(buffer); ++index) {
        if (buffer[index] != 0) { printf("FAIL: memset\n"); return 1; }
    }

    for (index = 0; index < sizeof(source); ++index)
        source[index] = (unsigned char)(index * 7u + 1u);
    h700_memset(buffer, 0xaa, sizeof(buffer));
    h700_memcpy(buffer, source, sizeof(buffer));
    if (memcmp(buffer, source, sizeof(buffer)) != 0) {
        printf("FAIL: memcpy\n");
        return 1;
    }

    if (memset(buffer, 0x5a, 4) != buffer || memset(buffer, 0, 0) != buffer) {
        printf("FAIL: memset return value\n");
        return 1;
    }
    if (memcpy(buffer, source, 0) != buffer) {
        printf("FAIL: memcpy return value\n");
        return 1;
    }

    printf("PASS: freestanding memory primitives\n");
    return 0;
}