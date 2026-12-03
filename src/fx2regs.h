/* SPDX-License-Identifier: AGPL-3.0-only */
/* Minimal FX2LP register map: only what this firmware uses. */
#ifndef FX2REGS_H
#define FX2REGS_H
typedef unsigned char  u8;
typedef unsigned int   u16;

#define XREG(a, n) __xdata __at(a) volatile u8 n
XREG(0xE400, GPIF_WAVE[128]);
XREG(0xE600, CPUCS);        XREG(0xE601, IFCONFIG);
XREG(0xE602, PINFLAGSAB);   XREG(0xE604, FIFORESET);
XREG(0xE60A, REVID);        XREG(0xE60B, REVCTL);
XREG(0xE610, EP1OUTCFG);    XREG(0xE611, EP1INCFG);
XREG(0xE612, EP2CFG);       XREG(0xE613, EP4CFG);
XREG(0xE614, EP6CFG);       XREG(0xE615, EP8CFG);
XREG(0xE618, EP2FIFOCFG);
XREG(0xE620, EP2AUTOINLENH);XREG(0xE621, EP2AUTOINLENL);
XREG(0xE648, INPKTEND);     XREG(0xE65D, USBIRQ);
XREG(0xE670, PORTACFG);     XREG(0xE671, PORTCCFG);  XREG(0xE672, PORTECFG);
XREG(0xE678, I2CS);         XREG(0xE679, I2DAT);     XREG(0xE67A, I2CTL);
XREG(0xE680, USBCS);        XREG(0xE683, TOGCTL);
XREG(0xE68A, EP0BCH);       XREG(0xE68B, EP0BCL);
XREG(0xE6A0, EP0CS);        XREG(0xE6A3, EP2CS);
XREG(0xE6B8, SETUPDAT[8]);
XREG(0xE6C0, GPIFWFSELECT); XREG(0xE6C1, GPIFIDLECS);
XREG(0xE6C2, GPIFIDLECTL);  XREG(0xE6C3, GPIFCTLCFG);
XREG(0xE6C6, FLOWSTATE);
XREG(0xE6D2, EP2GPIFFLGSEL);XREG(0xE6D3, EP2GPIFPFSTOP);
XREG(0xE6F3, GPIFREADYCFG); XREG(0xE6F5, GPIFABORT);
XREG(0xE740, EP0BUF[64]);

__sfr __at(0xAA) EP2468STAT;   /* bit0 EP2 empty, bit1 EP2 full */
__sfr __at(0xB2) OEA;
__sfr __at(0xB3) OEB;
__sfr __at(0xBB) GPIFTRIG;     /* bit7 DONE; write 0x04 = FIFO read into EP2 */
__sfr __at(0xA8) IE;

/* Some E6xx registers need a gap between accesses (TRM "SYNCDELAY"). */
#define NOP __asm__("nop")
#define SYNC() do { NOP; NOP; NOP; NOP; NOP; NOP; NOP; NOP; } while (0)
#define HIGH_SPEED() (USBCS & 0x80)
#endif
