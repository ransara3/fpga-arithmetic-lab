#ifndef DEMO_PLATFORM_H
#define DEMO_PLATFORM_H
#include <stdint.h>
#include "baremetal_hw.h"
#define COUNTS_PER_SECOND DEMO_TIMER_HZ
static inline uint32_t Xil_In32(uint32_t address) {
 uint32_t value=*(volatile uint32_t *)(uintptr_t)address;
 __asm__ volatile("dmb sy" ::: "memory");
 return value;
}
static inline void Xil_Out32(uint32_t address,uint32_t value) {
 __asm__ volatile("dmb sy" ::: "memory");
 *(volatile uint32_t *)(uintptr_t)address=value;
 __asm__ volatile("dmb sy" ::: "memory");
}
uint64_t platform_ticks(void);
int platform_init(void);
void platform_putc(uint8_t value);
int platform_getc(void);
#endif
