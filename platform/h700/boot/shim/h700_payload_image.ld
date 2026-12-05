/* P4 payload image: loaded into the DRAM window at 0x50000000 by the shim. */
ENTRY(h700_shim_vectors)

SECTIONS
{
    . = 0x50000000;
    .vectors : { KEEP(*(.vectors)) }
    .text : { *(.text*) }
    .rodata : { *(.rodata*) }
    .data : { *(.data*) }

    __bss_start = .;
    .bss : { *(.bss*) *(COMMON) }
    __bss_end = .;

    .stack (NOLOAD) : ALIGN(8)
    {
        . = . + 0x1000;          /* 4 KiB stack inside the payload window */
        h700_shim_stack_top = .;
    }

    _end = .;

    /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) }
}

/* The shim's window is 2 MiB at 0x50000000; the payload must stay inside it. */
ASSERT(_end <= 0x50200000, "P4 payload exceeds the 2 MiB shim window")