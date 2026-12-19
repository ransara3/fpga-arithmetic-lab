.syntax unified
.cpu cortex-a9
.arm
.section .vectors,"ax"
.global _start
.type _start,%function
_start:
 b reset_handler
 b fault
 b fault
 b fault
 b fault
 b fault
 b fault
 b fault
.section .text.start,"ax"
reset_handler:
 cpsid if
 cps #0x13
 /* Fresh-system-reset JTAG launch only: run privileged, MMU/caches disabled. */
 dsb sy
 mrc p15,0,r0,c1,c0,0
 bic r0,r0,#1
 bic r0,r0,#4
 bic r0,r0,#0x1000
 bic r0,r0,#0x800
 bic r0,r0,#0x2000
 mcr p15,0,r0,c1,c0,0
 mov r0,#0
 mcr p15,0,r0,c8,c7,0
 mcr p15,0,r0,c7,c5,0
 mcr p15,0,r0,c7,c5,6
 ldr r0,=_start
 mcr p15,0,r0,c12,c0,0
 isb sy
 ldr sp,=__stack_top
 ldr r0,=__bss_start
 ldr r1,=__bss_end
 mov r2,#0
1:
 cmp r0,r1
 strlo r2,[r0],#4
 blo 1b
 bl main
fault:
 cpsid if
 wfi
 b fault
.size _start,32
.section .note.GNU-stack,"",%progbits
