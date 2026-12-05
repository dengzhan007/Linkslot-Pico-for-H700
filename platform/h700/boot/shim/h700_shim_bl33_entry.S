/*
 * P4 shim in the deployed BL33 slot layout.
 *
 * The slot at 0x4a000000 starts with one A32 branch, keeps +4..+0x63f for the
 * vendor header (native SPL writes it at runtime), and puts the exception
 * vector table at +0x1000. This stub is that first branch; the linker script
 * h700_shim_bl33_image.ld places everything else.
 */
.syntax unified
.arch armv7-a
.arm

.section .bl33_entry, "ax"
.align 2
.global h700_shim_bl33_entry
.type h700_shim_bl33_entry, %function
h700_shim_bl33_entry:
    b   h700_shim_vectors
.size h700_shim_bl33_entry, . - h700_shim_bl33_entry