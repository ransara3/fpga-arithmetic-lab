/* Register-level Zynq-7000 driver, no AMD BSP or Vitis dependencies.
   Assumes fresh system reset and matching XSA ps7_init via Vivado XSDB.
   Addresses/clock values come from XSA except fixed architectural timer base.
   Register definitions: AMD UG585, UART and Cortex-A9 global timer. */
#include "platform.h"
#define UART(off) (DEMO_UART_BASEADDR+(off))
#define TIMER 0xf8f00200u
uint64_t platform_ticks(void) {
 uint32_t hi,lo,again;
 do {hi=Xil_In32(TIMER+4);lo=Xil_In32(TIMER);again=Xil_In32(TIMER+4);}while(hi!=again);
 return ((uint64_t)hi<<32)|lo;
}
int platform_init(void) {
 unsigned div,cd,best_div=0,best_cd=0,best_error=0xffffffffu;
 /* Disable timer, clear counter, enable with prescaler=0 and IRQ disabled. */
 Xil_Out32(TIMER+8,0);Xil_Out32(TIMER,0);Xil_Out32(TIMER+4,0);Xil_Out32(TIMER+8,1);
 /* Disable UART RX/TX and interrupts; no hardware flow control. */
 Xil_Out32(UART(0),0x28);Xil_Out32(UART(0x0c),0xffffffffu);
 Xil_Out32(UART(0x24),0);Xil_Out32(UART(4),0x20); /* normal 8N1, ref clock */
 for(div=4;div<=255;div++) {
  unsigned denom=115200u*(div+1);
  cd=(DEMO_UART_CLOCK_HZ+denom/2)/denom;
  if(cd && cd<=65535) {
   unsigned actual=DEMO_UART_CLOCK_HZ/(cd*(div+1));
   unsigned error=actual>115200?actual-115200:115200-actual;
   if(error<best_error){best_error=error;best_div=div;best_cd=cd;}
  }
 }
 if(!best_cd || best_error>3456)return 0; /* reject baud error >3% */
 Xil_Out32(UART(0x18),best_cd);Xil_Out32(UART(0x34),best_div);
 Xil_Out32(UART(0),0x2b); /* disabled plus RX/TX reset */
 uint64_t t=platform_ticks();
 while(Xil_In32(UART(0))&3)if(platform_ticks()-t>COUNTS_PER_SECOND)return 0;
 Xil_Out32(UART(0x20),1);Xil_Out32(UART(0x1c),0); /* RX threshold, no RX IRQ timeout */
 Xil_Out32(UART(0),0x114); /* stop break, enable RX and TX */
 return 1;
}
void platform_putc(uint8_t value) {
 while(Xil_In32(UART(0x2c))&0x10) {} /* TX full */
 Xil_Out32(UART(0x30),value);
}
int platform_getc(void) {
 if(Xil_In32(UART(0x2c))&2)return -1; /* RX empty */
 /* Clear sticky UART error indications; line parser resynchronizes at LF. */
 Xil_Out32(UART(0x14),Xil_In32(UART(0x14)) & 0xe0u);
 return (int)(Xil_In32(UART(0x30))&255);
}
