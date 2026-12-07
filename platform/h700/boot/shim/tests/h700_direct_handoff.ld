/*
 * Linker script for the direct-handoff fixture only.
 *
 * Placed at 0x30000 to match the audited SPL BSS layout (0x30000 + 0x4000), so
 * the code/BSS gates in tools/audit-h700-spl-elf.py apply unchanged.
 */
ENTRY(_start)
SECTIONS
{
  . = 0x30000;
  .text : { *(.text .text.*) }
  .rodata : { *(.rodata .rodata.*) }
  .data : { *(.data .data.*) }
  . = ALIGN(8);
  .bss : { __bss_start = .; *(.bss .bss.*) *(COMMON) __bss_end = .; }
  /DISCARD/ : { *(.comment) *(.note*) *(.ARM.attributes) }
}
