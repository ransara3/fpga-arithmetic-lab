ENTRY(_start)
MEMORY { DDR (rwx) : ORIGIN = 0x00100000, LENGTH = 256K }
SECTIONS {
 .vectors : { KEEP(*(.vectors)) } > DDR
 .text : { *(.text.start) *(.text*) *(.rodata*) } > DDR
 .data : { *(.data*) } > DDR
 .ARM.exidx : { *(.ARM.exidx*) } > DDR
 .bss (NOLOAD) : {
  . = ALIGN(8); __bss_start = .;
  *(.bss*) *(COMMON)
  . = ALIGN(8); __bss_end = .;
 } > DDR
 .stack (NOLOAD) : {
  . = ALIGN(16); __stack_bottom = .;
  . += 64K; __stack_top = .;
 } > DDR
 /DISCARD/ : { *(.comment) *(.note*) }
}
ASSERT(__stack_top <= ORIGIN(DDR)+LENGTH(DDR), "Firmware exceeds reserved DDR")
