/* fw.ld -- minimal freestanding linker script for the Q15 detection path.
 * T4-1 (G5). Memory map is a representative Cortex-M4 layout (STM32F4-class
 * Flash/SRAM origin); segment sizes reported by arm-none-eabi-size do not
 * depend on the origin addresses, only on the section contents.
 */
ENTRY(ftq_detect_frame)

MEMORY
{
    FLASH (rx) : ORIGIN = 0x08000000, LENGTH = 512K
    SRAM  (rw) : ORIGIN = 0x20000000, LENGTH = 128K
}

SECTIONS
{
    .text : {
        .text*
        .rodata*
        .ARM.extab*
        .ARM.exidx*
    } > FLASH

    .data : {
        .data*
    } > SRAM

    .bss : {
        .bss*
    } > SRAM
}
