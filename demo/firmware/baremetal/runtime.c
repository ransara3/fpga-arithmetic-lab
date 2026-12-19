/* Small freestanding subset used by the bounded command parser. */
#include "string.h"
void *memset(void *s,int v,size_t n){unsigned char *p=s;while(n--)*p++=(unsigned char)v;return s;}
void *memcpy(void *d,const void *s,size_t n){unsigned char *a=d;const unsigned char *b=s;while(n--)*a++=*b++;return d;}
void *memmove(void *d,const void *s,size_t n){unsigned char *a=d;const unsigned char *b=s;if(a<b){while(n--)*a++=*b++;}else{while(n){n--;a[n]=b[n];}}return d;}
size_t strlen(const char *s){const char *p=s;while(*p)p++;return (size_t)(p-s);}
int strcmp(const char *a,const char *b){while(*a&&*a==*b){a++;b++;}return (unsigned char)*a-(unsigned char)*b;}
static int separator(char c,const char *delim){while(*delim)if(c==*delim++)return 1;return 0;}
char *strtok(char *s,const char *delim){static char *next;if(!s)s=next;if(!s)return 0;while(*s&&separator(*s,delim))s++;if(!*s){next=0;return 0;}char *token=s;while(*s&&!separator(*s,delim))s++;if(*s){*s=0;next=s+1;}else next=0;return token;}
