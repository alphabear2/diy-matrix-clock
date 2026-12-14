#include "delay.h"
#include "sys.h"

/* Loop counts are for the STC15 1T core at 18.432 MHz (djnz = 4 clocks). */
/* used between I2C clock edges: 4 turns keep SCL slower than the original build */
void delay_1us(void) __naked
{
	__asm
		mov	r7,#4
	00001$:
		djnz	r7,00001$
		ret
	__endasm;
}

void delay_ms(uint8_t ms) __naked
{
	ms;	/* passed in dpl */
	__asm
		mov	r5,dpl
	00001$:
		mov	r6,#18
		mov	r7,#235
	00002$:
		djnz	r7,00002$
		djnz	r6,00002$
		djnz	r5,00001$
		ret
	__endasm;
}
