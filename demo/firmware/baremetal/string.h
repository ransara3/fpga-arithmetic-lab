#ifndef DEMO_STRING_H
#define DEMO_STRING_H
#include <stddef.h>
void *memset(void *s,int value,size_t n);
void *memcpy(void *dest,const void *src,size_t n);
void *memmove(void *dest,const void *src,size_t n);
size_t strlen(const char *s);
int strcmp(const char *a,const char *b);
char *strtok(char *s,const char *delimiters);
#endif
