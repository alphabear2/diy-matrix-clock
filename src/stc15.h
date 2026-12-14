/* STC15W1K24S registers used by this firmware (replaces Keil's STC15.H). */
#ifndef _STC15_H_
#define _STC15_H_
__sfr __at(0x80) P0;
__sfr __at(0x90) P1;
__sfr __at(0xA0) P2;
__sfr __at(0xB0) P3;
__sfr __at(0xC0) P4;
__sfr __at(0xC8) P5;
__sfr __at(0x93) P0M1;
__sfr __at(0x94) P0M0;
__sfr __at(0x91) P1M1;
__sfr __at(0x92) P1M0;
__sfr __at(0x95) P2M1;
__sfr __at(0x96) P2M0;
__sfr __at(0xB1) P3M1;
__sfr __at(0xB2) P3M0;
__sfr __at(0x8E) AUXR;
__sfr __at(0x89) TMOD;
__sfr __at(0x8A) TL0;
__sfr __at(0x8C) TH0;
__sfr __at(0xC2) IAP_DATA;
__sfr __at(0xC3) IAP_ADDRH;
__sfr __at(0xC4) IAP_ADDRL;
__sfr __at(0xC5) IAP_CMD;
__sfr __at(0xC6) IAP_TRIG;
__sfr __at(0xC7) IAP_CONTR;
__sbit __at(0x8C) TR0;
__sbit __at(0x8D) TF0;
__sbit __at(0xA9) ET0;
__sbit __at(0xAF) EA;
__sfr __at(0x98) SCON;
__sfr __at(0x99) SBUF;
__sfr __at(0xA2) P_SW1;
__sfr __at(0xD6) T2H;
__sfr __at(0xD7) T2L;
__sbit __at(0x98) RI;
__sbit __at(0x99) TI;
__sbit __at(0xAC) ES;
#define _nop_() __asm__("nop")
#endif
