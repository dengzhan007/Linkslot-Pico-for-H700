/* Standalone P4 shim image: vectors at the loader base, stack inside the slot. */
ENTRY(h700_shim_vectors)

SECTIONS
{
    . = 0x4a000000;
    .vectors : { KEEP(*(.vectors)) }
    .text : { *(.text*) }
    .rodata : { *(.rodata*) }
    .data : { *(.data*) }

    __bss_start = .;
    .bss : { *(.bss*) *(COMMON) }
    __bss_end = .;

    .stack (NOLOAD) : ALIGN(8)
    {
        . = . + 0x1000;          /* 4 KiB stack, inside the 32 KiB slot */
        h700_shim_stack_top = .;
    }

    _end = .;

    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) }
}

ASSERT(_end <= 0x4a008000, "P4 shim image exceeds the 32 KiB BL33 slot")