#include "holidays.h"
#include "sys.h"
#include "rtc.h"
#include "display.h"
#ifdef WITH_LINK
#include "comm.h"
#endif

	/*
	 э = \xFD
	*/
	
__bit holiday; 

__code char hd_01_01[] = "З новим роком!!!";
__code char hd_01_22[] = "День соборності України";
__code char hd_02_14[] = "День Святого Валентина";
__code char hd_02_16[] = "День єдності";
__code char hd_04_01[] = "День сміху";
__code char hd_04_26[] = "День памяті ЧАЕС";
__code char hd_04_30[] = "День прикордонника";
__code char hd_05_15[] = "День сімї";
__code char hd_06_01[] = "День захисту дітей";
__code char hd_06_28[] = "День конституції";
__code char hd_07_15[] = "День Української Державності";
__code char hd_08_12[] = "День молоді";
__code char hd_08_23[] = "День прапора";
__code char hd_08_24[] = "День незалежності";
__code char hd_09_01[] = "День знань";
__code char hd_09_21[] = "День миру";
__code char hd_10_01[] = "День захисників України";
__code char hd_10_27[] = "День Української мови";
__code char hd_10_28[] = "День визволення від фашистів";
__code char hd_12_06[] = "День святого Миколая День ЗСУ";
__code char hd_12_25[] = "Різдво Христове";
__code char hd_12_31[] = "Щедрий вечір";
__code char hd_256_day[] = "День програміста";
__code char hd_05_02_SUN_matherday[] = "День матері";
__code char hd_05_03_THU_vishivankaday[] = "День вишиванки";
__code char hd_06_03_SUN_fatherday[] = "День батька";
__code char hd_07_lastfriday[] = "День системного адміністратора";
__code char hd_08_02_SUM_buildersday[] = "День будівельника";
__code char hd_08_beerday[] = "Міжнародний день пива, будьмо ;)";
__code char hd_10_01_SUN_educatorday[] = "День працівника освіти";
__code char hd_11_04_SAT_holodomorsday[] = "День памяті жертв голодомору";

/* Only public holidays live here. Personal dates are added from the ESP32 web page
   ("Свої свята"), or by adding entries to this table. */
HOLIDAY __code holidays[] = {
	hAN( 1, 1, hd_01_01),
	hAN( 1, 22, hd_01_22),
	hAN( 2, 14, hd_02_14),
	hAN( 2, 16, hd_02_16),
	hAN( 4, 1, hd_04_01),
	hAN( 4, 26, hd_04_26),
	hAN( 4, 30, hd_04_30),
	hAN( 5, 15, hd_05_15),
	hAN( 6, 1, hd_06_01),
	hAN( 6, 28, hd_06_28),
	hAN( 7, 15, hd_07_15),
	hAN( 8, 12, hd_08_12),
	hAN( 8, 23, hd_08_23),
	hAN( 8, 24, hd_08_24),
	hAN( 9, 1, hd_09_01),
	hAN( 9, 21, hd_09_21),
	hAN( 10, 1, hd_10_01),
	hAN( 10, 27, hd_10_27),
	hAN( 10, 28, hd_10_28),
	hAN( 12, 6, hd_12_06),
	hAN( 12, 25, hd_12_25),
	hAN( 12, 31, hd_12_31),
	hADN( 256, hd_256_day ),
	hAWN( 5, W2, SUN, hd_05_02_SUN_matherday),
	hAWN( 5, W3, THU, hd_05_03_THU_vishivankaday),
	hAWN( 6, W3, SUN, hd_06_03_SUN_fatherday),
	hAWL( 7, FRY, hd_07_lastfriday),
	hAWN( 8, W2, SUN, hd_08_02_SUM_buildersday),
	hAWN( 8, W1, FRY, hd_08_beerday),
	hAWN( 10, W1, SUN, hd_10_01_SUN_educatorday),
	hAWN( 11, W4, SAT, hd_11_04_SAT_holodomorsday),
};

__xdata uint8_t wdays[5];

void checkWeekDays(void)
{
	uint8_t i, t;
	int8_t w = rtc.wday;

	for( i = 0; i < 5; i++ ) {
		wdays[i] = 0;
	}
	w = rtc.date;
	while( w > 7 ) {
		w -=7;
	}
	t = rtcDaysInMonth();
	for( i = 0; (( i < 5 ) && ( w <= t )); i++, w+=7 ) {
		wdays[i] = w;
	}

	return;
}

__bit checkLastWeek(void)
{
	if( wdays[W5] == 0 ) {
		if( wdays[W4] == rtc.date )
			return 1;
	}
	else {
		if( wdays[W5] == rtc.date )
			return 1;
	}

	return 0;
}

__bit checkWeekDay(uint8_t weekly)
{
		return wdays[weekly] == rtc.date;
}

void checkHolidays(void)
{
	uint8_t i;

	holiday = 0;
	render_buffer_size = 0;

#ifdef WITH_LINK
	if (commTextKind) {
		/* text sent by the ESP32 replaces today's built-in holiday */
		holiday = 1;
		renderHoliday(commTextLen + 1, (char *)commText);
		return;
	}
#endif

	checkWeekDays();

	for(i=0; (i < ELEMENTS(holidays)) && (holiday == 0); i++) {
		switch(( holidays[i].month & 0xF0) >> 4) {
			case 0: {
				if((holidays[i].day == rtc.date) && ((holidays[i].month & 0x0F) == rtc.month)) {
					holiday = 1;
					renderHoliday(holidays[i].length, holidays[i].ptr);
					break;
				}
				break;
			}
			case 1:
			case 2:
			case 3:
			case 4:
			case 5: {
				if(((holidays[i].month & 0x0F) == rtc.month)&&(rtc.wday == holidays[i].day)&&checkWeekDay((( holidays[i].month & 0x70) >> 4)-1)) {
					holiday = 1;
					renderHoliday(holidays[i].length, holidays[i].ptr);
				}
				break;
			}
			case 6: {
				if(rtcYearDay()==((((uint16_t)holidays[i].month & 0x01) << 8) | holidays[i].day)) {
					holiday = 1;
					renderHoliday(holidays[i].length, holidays[i].ptr);
				}
				break;
			}
			case 7: {
				if(((holidays[i].month & 0x0F) == rtc.month)&&(rtc.wday == holidays[i].day)&&checkLastWeek()) {
					holiday = 1;
					renderHoliday(holidays[i].length, holidays[i].ptr);
				}
				break;
			}
			default: {
				holiday = 0;
				render_buffer_size = 0;
			}
		}
	}

	return;
}