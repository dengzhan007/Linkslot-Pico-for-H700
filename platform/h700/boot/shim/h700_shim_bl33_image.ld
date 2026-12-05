/*
 * P4 shim linked as the deployed BL33 image.
 *
 * Layout measured from the reference loader and required by the host builder:
 *   +0x0000  one A32 branch to the vector table
 *   +0x0004  vendor header window, stays zero in the file (SPL fills it)
 *   +0x0640  end of the reserved window
 *   +0x1000  exception vector table
 * Everything must fit the 32 KiB slot.
 */
ENTRY(h700_shim_bl33_entry)

SECTIONS
{
    . = 0x4a000000;
    .bl33_entry : { KEEP(*(.bl33_entry)) }

    . = 0x4a001000;
    .vectors : { KEEP(*(.vectors)) }
    .text : { *(.text*) }
    .rodata : { *(.rodata*) }
    .data : { *(.data*) }

    __bss_start = .;
    .bss : { *(.bss*) *(COMMON) }
    __bss_end = .;

    .stack (NOLOAD) : ALIGN(8)
    {
        . = . + 0x2400;          /* 9 KiB: mount leaves ~1.1 KiB in 8 KiB, not enough for open */
        h700_shim_stack_top = .;
    }

    _end = .;

    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) }
}

ASSERT(_end <= 0x4a008000, "P4 shim BL33 image exceeds the 32 KiB slot")