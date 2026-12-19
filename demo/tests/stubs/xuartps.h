typedef struct {unsigned BaseAddress;} XUartPs_Config;
typedef struct {int unused;} XUartPs;
typedef struct {unsigned BaudRate,DataBits,Parity;unsigned char StopBits;} XUartPsFormat;
#define XUARTPS_FORMAT_8_BITS 0
#define XUARTPS_FORMAT_NO_PARITY 0
#define XUARTPS_FORMAT_1_STOP_BIT 0
#define XUARTPS_OPER_MODE_NORMAL 0
#define XUARTPS_FIFO_OFFSET 0
XUartPs_Config *XUartPs_LookupConfig(unsigned a);
int XUartPs_CfgInitialize(XUartPs *u,XUartPs_Config *c,unsigned b);
int XUartPs_SetDataFormat(XUartPs *u,XUartPsFormat *f);
void XUartPs_SetOperMode(XUartPs *u,unsigned m);
void XUartPs_SendByte(unsigned b,uint8_t c);
unsigned XUartPs_IsReceiveData(unsigned b);
unsigned XUartPs_ReadReg(unsigned b,unsigned o);

#define XUARTPS_OPTION_RESET_TX 16
#define XUARTPS_OPTION_RESET_RX 8
#define XUARTPS_OPTION_STOP_BREAK 64
void XUartPs_SetOptions(XUartPs *u,unsigned short options);
void XUartPs_EnableUart(XUartPs *u);
