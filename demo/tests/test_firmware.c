#include <assert.h>
#include <stdio.h>
#define main firmware_main
#include "../firmware/main.c"
#undef main
static uint32_t regs[1024];static char output[4096];static unsigned outlen,writes,starts;static uint64_t clock_ticks;
uint32_t Xil_In32(unsigned a){return regs[a/4];}
void Xil_Out32(unsigned a,uint32_t v){
 writes++;regs[a/4]=v;if(a)return;
 if(v==4){if(!(regs[1]&ACTIVE)){regs[1]=UPLOADING;regs[0xe8/4]++;}}
 else if(v==8){if(!(regs[1]&ACTIVE)){regs[1]=0;regs[0xe8/4]++;}}
 else if(v==1||v==2){
  regs[0xe4/4]=regs[2]|256;for(unsigned i=0;i<4;i++){regs[0x100/4+i]=regs[4+i];regs[0x110/4+i]=regs[8+i];}
  regs[0xe8/4]++;
  if(v==2)regs[1]=ARMED|4096;
  else {starts++;regs[0xf0/4]++;regs[1]=4096|((regs[2]>>4)==0?6:(regs[2]>>4)==1?0x18:0x20);}
 }
}
void XTime_GetTime(XTime *t){*t=clock_ticks++;}
void XUartPs_SendByte(unsigned b,uint8_t c){(void)b;assert(outlen<sizeof(output)-1);output[outlen++]=c;output[outlen]=0;}
XUartPs_Config *XUartPs_LookupConfig(unsigned a){static XUartPs_Config c;(void)a;return &c;}
int XUartPs_CfgInitialize(XUartPs *u,XUartPs_Config *c,unsigned b){(void)u;(void)c;(void)b;return 0;}
int XUartPs_SetDataFormat(XUartPs *u,XUartPsFormat *f){(void)u;(void)f;return 0;}
void XUartPs_SetOperMode(XUartPs *u,unsigned m){(void)u;(void)m;}
void XUartPs_SetOptions(XUartPs *u,unsigned short o){(void)u;(void)o;}
void XUartPs_EnableUart(XUartPs *u){(void)u;}
unsigned XUartPs_IsReceiveData(unsigned b){(void)b;return 0;}
unsigned XUartPs_ReadReg(unsigned b,unsigned o){(void)b;(void)o;return 0;}
static void request(const char *s){char b[1024];assert(strlen(s)<sizeof b);strcpy(b,s);outlen=0;output[0]=0;handle(b);}
int main(void){
 regs[0xe0/4]=0x42544e33;
 request("PING");assert(!strcmp(output,"PONG 2 25000000\n"));
 request("UPLOAD MUL 128 f123456789abcdef0123456789abcdef 80000000000000000000000000000003");
 assert(!strncmp(output,"OK UPLOAD ",10)&&starts==0&&(regs[1]&ARMED));
 assert(regs[4]==0x89abcdef&&regs[7]==0xf1234567&&regs[8]==3&&regs[11]==0x80000000);
 clock_ticks+=100000;request("STATE");assert(!strncmp(output,"STATE ",6)&&strstr(output," GUI MUL 128 "));
 assert(strstr(output,"f123456789abcdef0123456789abcdef 80000000000000000000000000000003"));
 request("CANCEL");assert(!strcmp(output,"OK CANCEL\n")&&!(regs[1]&ARMED));
 regs[0x40/4]=0x89abcdef;regs[0x5c/4]=0xf1234567;
 request("MUL 8 d b");assert(!strncmp(output,"OK MUL ",7)&&starts==1);
 assert(strstr(output,"f123456700000000000000000000000000000000000000000000000089abcdef"));
 unsigned before=writes;
 request("UPLOAD MUL 8 100 3");assert(!strcmp(output,"ERR operand_hex_or_range\n")&&writes==before);
 request("DIV 9 d 3");assert(!strcmp(output,"ERR width\n"));
 request("DIV 8 -1 3");assert(!strcmp(output,"ERR operand_hex_or_range\n"));
 request("MAT 3 01 02");assert(!strcmp(output,"ERR matrix_length\n"));
 request("UPLOAD MAT 3 01 02 03 04 05 06 07 08 09 09 08 07 06 05 04 03 02 01");
 assert(!strncmp(output,"OK UPLOAD ",10)&&starts==1);
 assert(regs[0x400/4+7]==4&&regs[0x500/4+16]==1);
 request("STATE");assert(strstr(output," GUI MAT 3 ")&&strlen(output)<2048);
 request("DIV 8 d 0");assert(!strncmp(output,"OK DIV ",7));
 request("GARBAGE");assert(!strcmp(output,"ERR command\n"));request("PING");assert(!strncmp(output,"PONG",4));
 regs[1]=1;request("UPLOAD MUL 8 d b");assert(!strcmp(output,"ERR busy\n"));
 regs[1]=0;assert(!wait_done(6));
 outlen=0;output[0]=0;for(unsigned i=0;i<1100;i++)rx_byte('x');rx_byte('\n');assert(!strcmp(output,"ERR line_too_long_or_timeout\n"));
 outlen=0;output[0]=0;for(const char *p="PING\r\n";*p;p++)rx_byte(*p);assert(!strncmp(output,"PONG",4));
 outlen=0;output[0]=0;rx_byte('M');clock_ticks+=300;rx_idle();rx_byte('\n');assert(!strcmp(output,"ERR line_too_long_or_timeout\n"));
 outlen=0;output[0]=0;for(const char *p="PING\n";*p;p++)rx_byte(*p);assert(!strncmp(output,"PONG",4));
 regs[1]=ACTIVE;regs[0xf0/4]=77;request("STATE");clock_ticks+=300;request("STATE");assert(!strcmp(output,"ERR fpga_timeout_reset_required\n"));
 regs[1]=ARMED;request("STATE");assert(!strncmp(output,"STATE ",6));
 regs[0xe0/4]=0x42544e31;request("PING");assert(!strcmp(output,"ERR new_bitstream_required\n"));
 puts("PASS firmware: upload never starts, stable input/result snapshots, full widths, matrix addressing, cancel, malformed recovery, active-only timeout (mock hardware)");
}
