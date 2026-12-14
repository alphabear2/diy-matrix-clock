/* Link to an ESP32 through the 4-pad programming header (build with -DWITH_LINK).
 *
 * P3.0 (RxD) and P3.1 (TxD) also drive two display rows, so the link works in a
 * short slot with all columns off, once a second: the clock sends its status and
 * the ESP32 answers straight away with commands. 57600 baud, 8N1.
 *
 * Frame: A5 5A LEN TYPE DATA[LEN] CRC8(poly 07 over LEN, TYPE, DATA)
 * The status carries a counter of received TEXT/TIME/BRIGHT frames, so that the
 * ESP32 can repeat a command which got lost.
 */
#ifndef _COMM_H_
#define _COMM_H_

#include "sys.h"

#define COMM_TEXT_MAX	40

#define COMM_STATUS	0x01	/* clock -> ESP32 */
#define COMM_TEXT	0x81	/* kind (0 none, 1 holiday, 2 show once), cp1251 text */
#define COMM_TIME	0x82	/* sec, min, hour, date, month, year (binary) */
#define COMM_BRIGHT	0x83	/* 0..5, 6 = automatic */
#define COMM_INTERVAL	0x84	/* 1..60 seconds between slots (kept in RAM) */
#define COMM_ISP	0x85	/* "ISP!": restart into the factory bootloader, so
				   that new firmware can be sent over these wires */

extern __xdata uint8_t commText[COMM_TEXT_MAX + 1];
extern __xdata uint8_t commTextLen;
extern __xdata uint8_t commTextKind;

extern volatile __bit commActive;	/* slot running: display is dark */
extern volatile __bit commReady;	/* status frame waits for a slot */
extern volatile __bit commDue;		/* time to prepare the next one */

void commInit(void);
void commSecond(void);		/* from the 1 s timer (interrupt) */
void commPrepare(void);		/* main loop: build the status frame */
void commProcess(void);		/* main loop: act on what was received */
void commBegin(void);		/* display interrupt, between two refreshes */
void commTick(void);		/* display interrupt, every tick of the slot */
void serial_isr(void) __interrupt(4);

#endif /* _COMM_H_ */
