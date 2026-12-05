/* Prints the shim layout constants so the host packer can assert them. */
#include <stdio.h>

#include "h700_shim_layout.h"

int main(void)
{
    printf("%u %u\n", H700_SHIM_BOOT_PARTITION_LBA, H700_SHIM_BOOT_PARTITION_SECTORS);
    return 0;
}