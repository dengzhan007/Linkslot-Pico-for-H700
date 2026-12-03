/* One-segment audit image placed exactly at the BL33 loader base.
   The size gate lives in scripts/audit-h700-shim-size.sh so the same image
   can be measured in report mode without failing the build. */
ENTRY(h700_shim_size_audit)

SECTIONS
{
    . = 0x4a000000;
    .text : { *(.text*) }
    .rodata : { *(.rodata*) }
    .data : { *(.data*) }
    .bss : { *(.bss*) *(COMMON) }
    _end_audit = .;
}