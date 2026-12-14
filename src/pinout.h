#ifndef _PINOUT_H_
#define _PINOUT_H_

#include "stc15.h"

__sbit __at(0xB0) row1;	//
__sbit __at(0xB1) row2;	//
__sbit __at(0xB2) row3;	//
__sbit __at(0xB3) row4;	//
__sbit __at(0xB4) row5;	//
__sbit __at(0xB5) row6;	//
__sbit __at(0xB6) row7;	//

__sbit __at(0x90) col1;	//
__sbit __at(0x91) col2;	//
__sbit __at(0x92) col3;	//
__sbit __at(0x93) col4;	//
__sbit __at(0x94) col5;	//
__sbit __at(0x95) col6;	//
__sbit __at(0x96) col7;	//
__sbit __at(0x97) col8;	//
__sbit __at(0xA0) col9;	//
__sbit __at(0xA1) col10;	//
__sbit __at(0xA2) col11;	//
__sbit __at(0xA3) col12;	//
__sbit __at(0xA4) col13;	//
__sbit __at(0xA5) col14;	//
__sbit __at(0xA6) col15;	//
__sbit __at(0xA7) col16;	//
__sbit __at(0x80) col17;	//
__sbit __at(0x81) col18;	//
__sbit __at(0x82) col19;	//
__sbit __at(0x83) col20;	//
__sbit __at(0x84) col21;	//
__sbit __at(0x85) col22;	//

__sbit __at(0xC2) sda;	// I2C SDA
__sbit __at(0xC1) scl;	// I2C SCL
__sbit __at(0xC0) swq;	// DS3231 SWQ

__sbit __at(0xC7) key_mer;	// 

__sbit __at(0xC6) key_set;	// set key
__sbit __at(0xC5) key_inc;	//  +  key
__sbit __at(0xC4) key_dec;	//  -  key

__sbit __at(0xCC) onewire; // ds18b20

__sbit __at(0xC3) beep;	// beeper

#endif /* _PINOUT_H_ */
