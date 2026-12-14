#pragma nooverlay
#include "sys.h"
#include "stc15.h"
#include "comm.h"
#include "display.h"
#include "rtc.h"
#include "settings.h"
#include "bmxx80.h"
#include "si7021.h"

#ifdef WITH_LINK

#define SLOT_MAX	200	/* ticks of 125 us: hard limit of one slot */
#define LEAD_IN		3	/* idle line before we send: the pins just carried
				   display data, the other UART must resynchronise */
#define REPLY_WAIT	48	/* silence after our frame: nobody there */
#define BYTE_GAP	4	/* silence after a received byte: reply ended */
#define TX_SIZE		24
#define RX_SIZE		64

__xdata uint8_t commText[COMM_TEXT_MAX + 1];
__xdata uint8_t commTextLen;
__xdata uint8_t commTextKind;

static __xdata uint8_t txBuf[TX_SIZE];
static __xdata uint8_t rxBuf[RX_SIZE];
static __xdata uint8_t sequence_no;
static __xdata uint8_t missed;
static __xdata uint8_t period;	/* seconds between slots; 0 = 1 s */
static __xdata uint8_t accepted;	/* commands received, for the ESP32 */

volatile __bit commActive;
volatile __bit commReady;
volatile __bit commDue;
static volatile __bit txDone;
static volatile __bit received;

static volatile __data uint8_t txPos;
static volatile __data uint8_t rxLen;
static __data uint8_t rxSeen, idle, slotLeft, lead;
static volatile __data uint8_t countdown;

void commInit(void)
{
	/* UART1 on P3.0/P3.1, baud rate from timer 2: 18432000 / 4 / 80 = 57600 */
	P_SW1 &= 0x3F;
	T2L = 0xB0;
	T2H = 0xFF;
	AUXR |= 0x15;		/* timer 2 run, 1T, clocks UART1 */
	SCON = 0x00;
	commActive = 0;
	commReady = 0;
	commDue = 0;
	received = 0;
	countdown = 3;
}

void commSecond(void)
{
	if (countdown && --countdown == 0)
		commDue = 1;
}

static uint8_t crcByte(uint8_t crc, uint8_t value)
{
	uint8_t i;

	crc ^= value;
	for (i = 0; i < 8; i++)
		crc = (crc & 0x80) ? (uint8_t)(crc << 1) ^ 0x07 : (uint8_t)(crc << 1);
	return crc;
}

void commPrepare(void)
{
	int16_t t, p = (int16_t)0x8000;
	uint16_t h = 0xFFFF;
	uint8_t i, crc, flags = 0;
	__xdata uint8_t *d = txBuf;

	commDue = 0;

	t = (int16_t)(int8_t)rtc.temp * 10;
	if (bmxx80HaveSensor()) {
		t = bmxx80GetTemp();
		p = bmxx80GetPressure();
		flags |= 1;
		if (bmxx80HaveSensor() == BME280_CHIP_ID) {
			h = bme280GetHumidity();
			flags |= 2;
		}
	}
	if (si7021SensorExists()) {
		t = si7021GetTemp();
		h = si7021GetHumidity();
		flags |= 4;
	}
	if (commTextKind)
		flags |= 8;

	*d++ = 0xA5;
	*d++ = 0x5A;
	*d++ = 19;
	*d++ = COMM_STATUS;
	*d++ = 2;			/* protocol version */
	*d++ = flags;
	*d++ = (uint16_t)t >> 8;	*d++ = t;	/* 0.1 C */
	*d++ = h >> 8;			*d++ = h;	/* 0.01 % */
	*d++ = (uint16_t)p >> 8;	*d++ = p;	/* 0.1 mm Hg */
	*d++ = rtc.hour;	*d++ = rtc.min;		*d++ = rtc.sec;
	*d++ = rtc.date;	*d++ = rtc.month;	*d++ = rtc.year;
	*d++ = rtc.wday;
	*d++ = dispMode;
	*d++ = ++sequence_no;
	*d++ = eep.bright;
	*d++ = accepted;

	crc = 0;
	for (i = 2; i < TX_SIZE - 1; i++)
		crc = crcByte(crc, txBuf[i]);
	*d = crc;

	commReady = 1;
}

/* ------------------------------------------------------------------ slot -- */

void commBegin(void)
{
	commReady = 0;
	commActive = 1;
	txDone = 0;
	rxLen = 0;
	rxSeen = 0;
	idle = 0;
	slotLeft = SLOT_MAX;

	displayClear();
	P3 |= 0x03;		/* latches high, so the UART owns the two pins */
	P3M0 &= ~0x01;		/* P3.0 stops driving its row: input */
	SCON = 0x50;		/* 8 bit UART, receiver on */
	ES = 1;
	lead = LEAD_IN;
}

void commTick(void)
{
	if (lead) {
		if (--lead == 0) {
			txPos = 1;
			SBUF = txBuf[0];
		}
		return;
	}

	if (rxLen != rxSeen) {
		rxSeen = rxLen;
		idle = 0;
	}
	else if (txDone) {
		idle++;
	}

	if (--slotLeft && !(txDone && idle >= (rxSeen ? BYTE_GAP : REPLY_WAIT)))
		return;

	ES = 0;
	SCON = 0x00;
	P3 &= 0x80;		/* rows off again */
	P3M0 |= 0x01;
	received = 1;
	commActive = 0;
}

void serial_isr(void) __interrupt(4)
{
	if (RI) {
		RI = 0;
		if (rxLen < RX_SIZE) {
			rxBuf[rxLen] = SBUF;
			rxLen++;
		}
	}
	if (TI) {
		TI = 0;
		if (txPos < TX_SIZE) {
			SBUF = txBuf[txPos];
			txPos++;
		}
		else {
			txDone = 1;
		}
	}
}

/* -------------------------------------------------------------- commands -- */

static void handle(uint8_t type, __xdata uint8_t *data, uint8_t len)
{
	uint8_t i;

	if (type == COMM_TEXT || type == COMM_TIME || type == COMM_BRIGHT)
		accepted++;

	if (type == COMM_ISP && len == 4 && data[0] == 'I' && data[1] == 'S' &&
	    data[2] == 'P' && data[3] == '!') {
		EA = 0;
		IAP_CONTR = 0x60;	/* software reset into the ISP area */
		for (;;)
			;
	}

	if (type == COMM_TEXT && len >= 1 && len <= COMM_TEXT_MAX + 1) {
		commTextKind = (len > 1 && data[0] <= 2) ? data[0] : 0;
		commTextLen = len - 1;
		for (i = 1; i < len; i++)
			commText[i - 1] = data[i];
		commText[len - 1] = 0;
		if (commTextKind == 2 && dispMode == MODE_MAIN) {
			/* start scrolling at once */
			widgetNumber = WI_HOLY;
			seqPos = 9;
			screenTime = 0;
			scroll_index = 0;
		}
	}
	else if (type == COMM_TIME && len == 6 && dispMode == MODE_MAIN) {
		if (data[0] < 60 && data[1] < 60 && data[2] < 24 &&
		    data[3] >= 1 && data[3] <= 31 && data[4] >= 1 && data[4] <= 12 && data[5] < 100) {
			rtc.sec = data[0];
			rtc.min = data[1];
			rtc.hour = data[2];
			rtc.date = data[3];
			rtc.month = data[4];
			rtc.year = data[5];
			rtcSaveTime();
			rtcSaveDate();
		}
	}
	else if (type == COMM_BRIGHT && len == 1 && data[0] <= 6) {
		eep.bright = data[0];
		displayBright = data[0];
	}
	else if (type == COMM_INTERVAL && len == 1 && data[0] >= 1 && data[0] <= 60) {
		period = data[0];
	}
}

void commProcess(void)
{
	uint8_t i = 0, k, n, crc, good = 0;

	if (!received)
		return;
	received = 0;

	while ((uint8_t)(i + 5) <= rxLen) {
		if (rxBuf[i] == 0xA5 && rxBuf[i + 1] == 0x5A) {
			n = rxBuf[i + 2];
			if (n <= COMM_TEXT_MAX + 1 && (uint8_t)(i + 5 + n) <= rxLen) {
				crc = 0;
				for (k = 0; k < (uint8_t)(n + 2); k++)
					crc = crcByte(crc, rxBuf[i + 2 + k]);
				if (crc == rxBuf[i + 4 + n]) {
					handle(rxBuf[i + 3], &rxBuf[i + 4], n);
					good = 1;
					i += 5 + n;
					continue;
				}
			}
		}
		i++;
	}

	/* at the chosen interval while somebody answers; after five unanswered
	   slots forget it and call every 5 s */
	if (good)
		missed = 0;
	else if (missed < 5)
		missed++;
	if (missed >= 5) {
		period = 0;
		countdown = 5;
	}
	else {
		countdown = period ? period : 1;
	}
}

#endif /* WITH_LINK */
