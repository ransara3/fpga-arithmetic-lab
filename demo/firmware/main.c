/* UART/AXI bridge only: all displayed arithmetic results are read from RTL. */
#include <stdint.h>
#include <string.h>
#ifdef DEMO_NO_VITIS
#include "baremetal/platform.h"
#else
#include "xparameters.h"
#include "xil_io.h"
#include "xuartps.h"
#include "xtime_l.h"
#include "demo_hw.h"
static XUartPs uart;
#endif
#define ACTIVE 1u
#define ARMED (1u<<10)
#define UPLOADING (1u<<11)
static uint32_t rd(unsigned off){return Xil_In32(DEMO_BASEADDR+off);}
static void wr(unsigned off,uint32_t value){Xil_Out32(DEMO_BASEADDR+off,value);}
static uint64_t now(void){
#ifdef DEMO_NO_VITIS
 return platform_ticks();
#else
 XTime t;XTime_GetTime(&t);return t;
#endif
}
static void send(const char *s){while(*s){
#ifdef DEMO_NO_VITIS
 platform_putc((uint8_t)*s++);
#else
 XUartPs_SendByte(DEMO_UART_BASEADDR,(uint8_t)*s++);
#endif
}}
static void number(unsigned value){char b[11];unsigned p=10;b[p]=0;do{b[--p]=(char)('0'+value%10);value/=10;}while(value);send(b+p);}
static void hex_words(const uint32_t *words,unsigned count){
 static const char hex[]="0123456789abcdef";char b[9];b[8]=0;
 while(count){uint32_t value=words[--count];for(unsigned i=0;i<8;i++)b[i]=hex[(value>>(28-4*i))&15];send(b);}
}
static void get_words(unsigned off,uint32_t *words,unsigned n){for(unsigned i=0;i<n;i++)words[i]=rd(off+4*i);}
static void result(unsigned off,unsigned n){uint32_t words[8];get_words(off,words,n);hex_words(words,n);}
static void error(const char *reason){send("ERR ");send(reason);send("\n");}
static int hexval(char c){if(c>='0'&&c<='9')return c-'0';if(c>='a'&&c<='f')return c-'a'+10;if(c>='A'&&c<='F')return c-'A'+10;return -1;}
static int parsehex(const char *s,unsigned bits,uint32_t *out){
 size_t n=strlen(s);memset(out,0,16);if(!n||n>(bits+3)/4)return 0;
 for(unsigned i=0;i<n;i++){int h=hexval(s[n-i-1]);if(h<0)return 0;out[i/8]|=(uint32_t)h<<((i%8)*4);}return 1;
}
static int width_mode(const char *s){
 if(!strcmp(s,"8"))return 0;
 if(!strcmp(s,"16"))return 1;
 if(!strcmp(s,"32"))return 2;
 if(!strcmp(s,"64"))return 3;
 if(!strcmp(s,"128"))return 4;
 return -1;
}
static int matrix_mode(const char *s){if(!strcmp(s,"3"))return 0;if(!strcmp(s,"5"))return 1;if(!strcmp(s,"7"))return 2;return -1;}
static int wait_done(unsigned mask){uint64_t t=now();while((rd(4)&(mask|1))!=mask)if(now()-t>COUNTS_PER_SECOND)return 0;return 1;}
static int begin_upload(void){
 /* BEGIN is an atomic hardware lock. A coincident manual start may win, in
    which case no operands are written and the caller reports busy safely. */
 wr(0,4);return (rd(4)&UPLOADING)!=0;
}
static void legacy_response(unsigned op,unsigned n){
 if(op==0){send("OK MUL ");result(0x40,8);send(" ");result(0x60,8);send(" ");number(rd(0xc0));send(" ");number(rd(0xc4));}
 else if(op==1){
  send("OK DIV ");result(0x80,4);send(" ");result(0x90,4);send(" ");result(0xa0,4);send(" ");result(0xb0,4);
  send(" ");number(rd(0xc8));send(" ");number(rd(0xcc));send(" ");number((rd(4)>>8)&1);send(" ");number((rd(4)>>9)&1);
 }else{
  send("OK MAT ");number(n);send(" ");number(rd(0xd0));
  for(unsigned r=0;r<n;r++)for(unsigned c=0;c<n;c++){send(" ");result(0x600+4*(7*r+c),1);}
 }send("\n");
}
struct snapshot {
 uint32_t revision,run_id,status,config,live,a[4],b[4],values[49],cycles[5],matrix_a[49],matrix_b[49];
 unsigned op,mode,size;
};
static int read_snapshot(struct snapshot *s){
 for(unsigned attempt=0;attempt<8;attempt++){
  s->revision=rd(0xe8);s->config=rd(0xe4);s->status=rd(4);s->run_id=rd(0xf0);s->live=rd(0x120);
  s->op=(s->config>>4)&3;s->mode=s->config&7;
  if(s->op>2||s->mode>(s->op==2?2u:4u))return 0;
  s->size=s->op==2?3+2*s->mode:8u<<s->mode;
  get_words(0x100,s->a,4);get_words(0x110,s->b,4);get_words(0xc0,s->cycles,5);
  if(s->op==0){get_words(0x40,s->values,8);get_words(0x60,s->values+8,8);}
  else if(s->op==1){for(unsigned i=0;i<4;i++)get_words(0x80+16*i,s->values+4*i,4);}
  else for(unsigned r=0;r<s->size;r++)for(unsigned c=0;c<s->size;c++){
   unsigned dense=r*s->size+c,offset=4*(7*r+c);
   s->matrix_a[dense]=rd(0x400+offset);s->matrix_b[dense]=rd(0x500+offset);s->values[dense]=rd(0x600+offset);
  }
  if(s->revision==rd(0xe8))return 1;
 }return 0;
}
static uint64_t active_since;
static uint32_t tracked_run;
static int tracking_active;
static void state_response(void){
 struct snapshot s;
 if(!read_snapshot(&s)){error("snapshot_busy");return;}
 if(s.status&ACTIVE){
  if(!tracking_active||tracked_run!=s.run_id){tracking_active=1;tracked_run=s.run_id;active_since=now();}
  else if(now()-active_since>COUNTS_PER_SECOND){error("fpga_timeout_reset_required");return;}
 }else tracking_active=0;
 send("STATE ");number(s.revision);send(" ");number(s.run_id);send(" ");number(s.status);send(" ");
 send((s.config&256)?"GUI ":"SW ");send(s.op==0?"MUL ":s.op==1?"DIV ":"MAT ");
 number(s.size);send(" ");number(s.live);send(" ");hex_words(s.a,4);send(" ");hex_words(s.b,4);
 if(s.op==0){send(" ");hex_words(s.values,8);send(" ");hex_words(s.values+8,8);send(" ");number(s.cycles[0]);send(" ");number(s.cycles[1]);}
 else if(s.op==1){
  for(unsigned i=0;i<4;i++){send(" ");hex_words(s.values+4*i,4);}
  send(" ");number(s.cycles[2]);send(" ");number(s.cycles[3]);send(" ");number((s.status>>8)&1);send(" ");number((s.status>>9)&1);
 }else{
  for(unsigned i=0;i<s.size*s.size;i++){send(" ");hex_words(s.matrix_a+i,1);}
  for(unsigned i=0;i<s.size*s.size;i++){send(" ");hex_words(s.matrix_b+i,1);}
  send(" ");number(s.cycles[4]);for(unsigned i=0;i<s.size*s.size;i++){send(" ");hex_words(s.values+i,1);}
 }
 send("\n");
}
static void handle(char *line){
 char *tokens[104],**t=tokens,*p;unsigned nt=0,upload=0,op,n=0;int mode;
 uint32_t a[4],b[4],values[98];
 for(p=strtok(line," \t");p;p=strtok(0," \t")){if(nt==104){error("too_many_tokens");return;}tokens[nt++]=p;}
 if(!nt){error("empty");return;}
 if(!strcmp(t[0],"PING")&&nt==1){
  if(rd(0xe0)!=0x42544e33){error("new_bitstream_required");return;}
  send("PONG 2 ");number(DEMO_CLOCK_HZ);send("\n");return;
 }
 if(!strcmp(t[0],"STATE")&&nt==1){state_response();return;}
 if(!strcmp(t[0],"CANCEL")&&nt==1){
  if(rd(4)&ACTIVE){error("busy");return;}
  wr(0,8);if(rd(4)&ACTIVE){error("busy");return;}send("OK CANCEL\n");return;
 }
 if(!strcmp(t[0],"UPLOAD")){upload=1;t++;nt--;if(!nt){error("syntax");return;}}
 if(!strcmp(t[0],"MUL")||!strcmp(t[0],"DIV")){
  if(nt!=4){error("syntax");return;}op=!strcmp(t[0],"DIV");mode=width_mode(t[1]);
  if(mode<0){error("width");return;}
  if(!parsehex(t[2],8u<<mode,a)||!parsehex(t[3],8u<<mode,b)){error("operand_hex_or_range");return;}
 }else if(!strcmp(t[0],"MAT")){
  if(nt<2){error("syntax");return;}op=2;mode=matrix_mode(t[1]);
  if(mode<0){error("size");return;}n=3+2*(unsigned)mode;
  if(nt!=2+2*n*n){error("matrix_length");return;}
  for(unsigned i=0;i<2*n*n;i++){if(!parsehex(t[2+i],8,a)){error("matrix_hex_or_range");return;}values[i]=a[0];}
 }else{error("command");return;}
 if(!begin_upload()){error("busy");return;}
 if(op<2){for(unsigned i=0;i<4;i++){wr(0x10+4*i,a[i]);wr(0x20+4*i,b[i]);}}
 else for(unsigned r=0;r<n;r++)for(unsigned c=0;c<n;c++){
  wr(0x400+4*(7*r+c),values[n*r+c]);wr(0x500+4*(7*r+c),values[n*n+n*r+c]);
 }
 wr(8,(op<<4)|(unsigned)mode);
 if(upload){
  wr(0,2);send("OK UPLOAD ");number(rd(0xe8));send("\n");return;
 }
 /* Legacy immediate commands remain available only for diagnostics; the GUI
    uses UPLOAD and never sends START. BTN3 starts GUI jobs in the RTL. */
 wr(0,1);
 if(!wait_done(op==0?6:op==1?0x18:0x20)){error("fpga_timeout_reset_required");return;}
 legacy_response(op,n);
}
static char rx_line[1024];static unsigned rx_len;static int rx_dropping;static uint64_t rx_last;
static void rx_idle(void){if((rx_len||rx_dropping)&&now()-rx_last>2*COUNTS_PER_SECOND){rx_len=0;rx_dropping=1;}}
static void rx_byte(char c){
 rx_last=now();if(c=='\r')return;
 if(c=='\n'){if(rx_dropping)error("line_too_long_or_timeout");else{rx_line[rx_len]=0;handle(rx_line);}rx_len=0;rx_dropping=0;}
 else if(!rx_dropping){if(c<' '||c>126||rx_len==sizeof(rx_line)-1){rx_dropping=1;rx_len=0;}else rx_line[rx_len++]=c;}
}
int main(void){
#ifdef DEMO_NO_VITIS
 if(!platform_init())return 1;
#else
 XUartPs_Config *cfg=XUartPs_LookupConfig(DEMO_UART_BASEADDR);
 XUartPsFormat fmt={115200,XUARTPS_FORMAT_8_BITS,XUARTPS_FORMAT_NO_PARITY,XUARTPS_FORMAT_1_STOP_BIT};
 if(!cfg||XUartPs_CfgInitialize(&uart,cfg,cfg->BaseAddress)!=0)return 1;
 if(XUartPs_SetDataFormat(&uart,&fmt)!=0)return 2;
 XUartPs_SetOperMode(&uart,XUARTPS_OPER_MODE_NORMAL);
 XUartPs_SetOptions(&uart,XUARTPS_OPTION_RESET_TX|XUARTPS_OPTION_RESET_RX|XUARTPS_OPTION_STOP_BREAK);
 XUartPs_EnableUart(&uart);
#endif
 for(;;){
#ifdef DEMO_NO_VITIS
  int c=platform_getc();if(c<0){rx_idle();continue;}rx_byte((char)c);
#else
  if(!XUartPs_IsReceiveData(DEMO_UART_BASEADDR)){rx_idle();continue;}
  rx_byte((char)XUartPs_ReadReg(DEMO_UART_BASEADDR,XUARTPS_FIFO_OFFSET));
#endif
 }
}
