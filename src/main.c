/* SPDX-License-Identifier: AGPL-3.0-only */
/* FX2LP 8-channel logic analyzer firmware.
 *
 * GPIF samples port B into EP2 (4 x 512 B, AUTOIN); the 8051 never touches
 * sample data. The CPU only polls EP0 and watches for the GPIF stopping.
 * Nothing here drives port B, and nothing writes the EEPROM. */
#include "fx2regs.h"
#include "protocol.h"

static u8 state, end_reason, configuration, starts;
static u16 clocks;

/* ---------- descriptors (each fits in the 64-byte EP0 buffer) ---------- */

static const __code u8 dev_desc[] = {
    18, 1, 0x00,0x02, 0xFF,0xFF,0xFF, 64,
    0x25,0x09, 0x81,0x38,          /* same VID:PID as the board's EEPROM */
    0x01,0x0A,                     /* bcdDevice 0A.01 marks this firmware */
    1, 2, 0, 1 };
static const __code u8 qual_desc[] = { 10, 6, 0x00,0x02, 0xFF,0xFF,0xFF, 64, 1, 0 };
static const __code u8 cfg_desc[] = {
    9, 2, 25,0, 1, 1, 0, 0x80, 50,
    9, 4, 0, 0, 1, 0xFF, 0, 0, 0,
    7, 5, 0x82, 2, 0x00,0x02, 0 };  /* max packet patched to 64 at full speed */
static const __code char str_mfr[]  = "fx2-la";
static const __code char str_prod[] = "FX2 Logic Analyzer";

/* ---------- capture engine ---------- */

static void gpif_abort(void)
{
    GPIFABORT = 0xFF;
    SYNC();
    while (!(GPIFTRIG & 0x80)) ;
}

static void fifo_reset(void)
{
    EP2FIFOCFG = 0x00; SYNC();     /* AUTOIN off while resetting */
    FIFORESET = 0x80;  SYNC();
    FIFORESET = 0x02;  SYNC();     /* not 0x82: the CBM9002A ignores that */
    FIFORESET = 0x00;  SYNC();
    /* AUTOIN | ZEROLENIN, 8-bit bus */
    EP2FIFOCFG = 0x0C; SYNC();
    if (HIGH_SPEED()) { EP2AUTOINLENH = 2; SYNC(); EP2AUTOINLENL = 0;  SYNC(); }
    else              { EP2AUTOINLENH = 0; SYNC(); EP2AUTOINLENL = 64; SYNC(); }
}

/* Waveform 0: S0 latches the bus; S0..Sn-1 wait; Sn tests EP2-full.
 * Period = wait clocks + 1. Full -> IDLE, else -> S0. */
static void build_waveform(u16 period)
{
    u16 left = period - 1;
    u8 s = 0, i;

    for (i = 0; i < 32; i++) GPIF_WAVE[i] = 0;
    while (left) {
        if (left >= 256) { GPIF_WAVE[s] = 0; left -= 256; }   /* 0 means 256 */
        else             { GPIF_WAVE[s] = (u8)left; left = 0; }
        GPIF_WAVE[8 + s] = s ? 0x00 : 0x02;                   /* DATA in S0 */
        s++;
    }
    GPIF_WAVE[s]      = 0x38;      /* branch: 1 -> S7 (idle), 0 -> S0 */
    GPIF_WAVE[8 + s]  = 0x01;      /* decision point */
    GPIF_WAVE[24 + s] = 0x36;      /* FIFO flag AND FIFO flag */
}

static void capture_start(u16 period)
{
    gpif_abort();
    fifo_reset();
    build_waveform(period);
    clocks = period;
    end_reason = END_NONE;
    starts++;
    state = ST_RUNNING;
    GPIFTRIG = 0x04;
    SYNC();
}

static void capture_end(u8 reason)
{
    if (state != ST_RUNNING) return;
    /* If the GPIF already stopped by itself, it was the full flag. */
    if (reason == END_STOPPED && (GPIFTRIG & 0x80)) reason = END_OVERRUN;
    gpif_abort();
    end_reason = reason;
    state = ST_DRAINING;
}

static void capture_discard(void)
{
    gpif_abort();
    if (state != ST_IDLE) end_reason = END_RESET;
    fifo_reset();
    state = ST_IDLE;
}

static void capture_poll(void)
{
    if (state == ST_RUNNING && (GPIFTRIG & 0x80))
        capture_end(END_OVERRUN);
    /* Queue the end packet (the remainder, or zero length) once there is room. */
    if (state == ST_DRAINING && !(EP2468STAT & 0x02)) {
        INPKTEND = 0x02;
        SYNC();
        state = ST_IDLE;
    }
}

/* ---------- I2C EEPROM read, every wait bounded ---------- */

static u8 i2c_wait(void)
{
    u16 n = 0;
    while (!(I2CS & 0x01)) if (++n == 5000) return 0;
    return !(I2CS & 0x04);                     /* bus error */
}
static u8 i2c_put(u8 b)
{
    I2DAT = b;
    return i2c_wait() && (I2CS & 0x02);        /* ACK */
}
static u8 eeprom_read(u8 addr, u8 len)
{
    u8 i, ok = 0;
    u16 n;

    I2CS = 0x80;
    if (!i2c_put(0xA0) || !i2c_put(addr)) goto stop;
    I2CS = 0x80;
    if (!i2c_put(0xA1)) goto stop;
    if (len == 1) I2CS = 0x20;                 /* LASTRD */
    i = I2DAT;                                 /* dummy read starts clocking */
    for (i = 0; i < len; i++) {
        if (!i2c_wait()) goto stop;
        if (i + 2 == len) I2CS = 0x20;
        if (i + 1 == len) I2CS = 0x40;         /* STOP before the last byte */
        EP0BUF[i] = I2DAT;
    }
    ok = 1;
stop:
    if (!ok) I2CS = 0x40;
    for (n = 0; (I2CS & 0x40) && n < 5000; n++) ;
    return ok;
}

/* ---------- EP0 ---------- */

static void ep0_send(u8 len)
{
    if (!SETUPDAT[7] && SETUPDAT[6] < len) len = SETUPDAT[6];
    EP0BCH = 0; SYNC();
    EP0BCL = len; SYNC();
}

static u8 send_string(const __code char *s)
{
    u8 n = 2;
    while (*s) { EP0BUF[n++] = *s++; EP0BUF[n++] = 0; }
    EP0BUF[0] = n; EP0BUF[1] = 3;
    ep0_send(n);
    return 1;
}

static u8 send_config(u8 type, u8 high)
{
    u8 i;
    for (i = 0; i < sizeof cfg_desc; i++) EP0BUF[i] = cfg_desc[i];
    EP0BUF[1] = type;
    if (!high) { EP0BUF[22] = 64; EP0BUF[23] = 0; }
    ep0_send(sizeof cfg_desc);
    return 1;
}

static u8 get_descriptor(void)
{
    u8 i, high = HIGH_SPEED() ? 1 : 0;
    switch (SETUPDAT[3]) {
    case 1:
        for (i = 0; i < sizeof dev_desc; i++) EP0BUF[i] = dev_desc[i];
        ep0_send(sizeof dev_desc);
        return 1;
    case 2: return send_config(2, high);
    case 7: return send_config(7, !high);      /* other-speed configuration */
    case 6:
        for (i = 0; i < sizeof qual_desc; i++) EP0BUF[i] = qual_desc[i];
        ep0_send(sizeof qual_desc);
        return 1;
    case 3:
        switch (SETUPDAT[2]) {
        case 0:
            EP0BUF[0] = 4; EP0BUF[1] = 3; EP0BUF[2] = 0x09; EP0BUF[3] = 0x04;
            ep0_send(4);
            return 1;
        case 1: return send_string(str_mfr);
        case 2: return send_string(str_prod);
        }
    }
    return 0;
}

static void ep2_reset_toggle(void)
{
    TOGCTL = 0x12; SYNC();                     /* select EP2 IN */
    TOGCTL = 0x32; SYNC();                     /* reset to DATA0 */
}

static u8 send2(u8 b)
{
    EP0BUF[0] = b; EP0BUF[1] = 0;
    ep0_send(2);
    return 1;
}

static u8 standard_request(void)
{
    u8 type = SETUPDAT[0], ep2 = (SETUPDAT[4] == 0x82);
    switch (SETUPDAT[1]) {
    case 0:                                    /* GET_STATUS */
        if (type == 0x80 || type == 0x81) return send2(0);
        if (type == 0x82) {
            if (ep2) return send2(EP2CS & 1);
            if (!(SETUPDAT[4] & 0x7F)) return send2(0);
        }
        return 0;
    case 1:                                    /* CLEAR_FEATURE */
    case 3:                                    /* SET_FEATURE */
        if (type == 0x00 && SETUPDAT[1] == 3 && SETUPDAT[2] == 2)
            return 1;                          /* TEST_MODE, done in silicon */
        if (type != 0x02 || SETUPDAT[2] != 0 || !ep2) return 0;
        if (SETUPDAT[1] == 3) EP2CS |= 1;
        else { EP2CS &= ~1; ep2_reset_toggle(); }
        return 1;
    case 6: return get_descriptor();
    case 8:
        EP0BUF[0] = configuration;
        ep0_send(1);
        return 1;
    case 9:
        if (SETUPDAT[2] > 1) return 0;
        capture_discard();
        ep2_reset_toggle();
        configuration = SETUPDAT[2];
        return 1;
    case 10:
        EP0BUF[0] = 0;
        ep0_send(1);
        return 1;
    case 11:
        if (SETUPDAT[2]) return 0;
        capture_discard();
        ep2_reset_toggle();
        return 1;
    }
    return 0;
}

static u8 vendor_request(void)
{
    u8 in = SETUPDAT[0] & 0x80, len = SETUPDAT[6];
    u16 value = SETUPDAT[2] | ((u16)SETUPDAT[3] << 8);

    switch (SETUPDAT[1]) {
    case REQ_GET_INFO:
        if (!in) return 0;
        EP0BUF[0] = 'F'; EP0BUF[1] = 'X'; EP0BUF[2] = 'L'; EP0BUF[3] = 'A';
        EP0BUF[4] = PROTO_VERSION;
        EP0BUF[5] = FW_MAJOR; EP0BUF[6] = FW_MINOR;
        EP0BUF[7] = REVID;
        EP0BUF[8] = CLOCKS_MIN; EP0BUF[9] = 0;
        EP0BUF[10] = CLOCKS_MAX & 0xFF; EP0BUF[11] = CLOCKS_MAX >> 8;
        ep0_send(12);
        return 1;
    case REQ_START:
        if (in || len || SETUPDAT[7] || !configuration) return 0;
        if (value < CLOCKS_MIN || value > CLOCKS_MAX) return 0;
        capture_start(value);
        return 1;
    case REQ_STOP:
        if (in || len || SETUPDAT[7]) return 0;
        if (value & 1) capture_discard();      /* throw away, no end packet */
        else capture_end(END_STOPPED);
        return 1;
    case REQ_GET_STATUS:
        if (!in) return 0;
        EP0BUF[0] = state;
        EP0BUF[1] = end_reason;
        EP0BUF[2] = starts;
        EP0BUF[3] = EP2468STAT & 0x03;
        ep0_send(4);
        return 1;
    case REQ_READ_EEPROM:
        if (!in || !len || len > 64 || SETUPDAT[7] || SETUPDAT[3]) return 0;
        if (!eeprom_read(SETUPDAT[2], len)) return 0;
        ep0_send(len);
        return 1;
    }
    return 0;
}

static void setup_poll(void)
{
    u8 ok = 0;
    if (USBIRQ & 0x10) {                       /* bus reset */
        USBIRQ = 0x10;
        configuration = 0;
        capture_discard();
    }
    if (!(USBIRQ & 0x01)) return;              /* SUDAV */
    USBIRQ = 0x01;
    switch (SETUPDAT[0] & 0x60) {
    case 0x00: ok = standard_request(); break;
    case 0x40: ok = vendor_request();   break;
    }
    if (!ok) EP0CS |= 0x01;                    /* stall */
    EP0CS |= 0x80;                             /* release the status stage */
}

/* ---------- init ---------- */

static void delay_ms(u16 ms)
{
    u16 i;
    while (ms--) for (i = 0; i < 1200; i++) NOP;
}

static void init(void)
{
    IE = 0;
    CPUCS = 0x10;      SYNC();                 /* 48 MHz, CLKOUT off */
    REVCTL = 0x03;     SYNC();
    IFCONFIG = 0xCA;   SYNC();                 /* 48 MHz internal, async, GPIF */
    OEA = 0; OEB = 0;
    PORTACFG = 0; PORTCCFG = 0; PORTECFG = 0;

    EP1OUTCFG = 0x20;  SYNC();                 /* only EP0 and EP2 exist */
    EP1INCFG  = 0x20;  SYNC();
    EP2CFG = 0xE0;     SYNC();                 /* bulk IN, 512 x 4 */
    EP4CFG = 0x20;     SYNC();
    EP6CFG = 0x20;     SYNC();
    EP8CFG = 0x20;     SYNC();

    GPIFABORT = 0xFF;  SYNC();
    GPIFREADYCFG = 0;  GPIFCTLCFG = 0;
    GPIFIDLECS = 0;    GPIFIDLECTL = 0;        /* data bus not driven at idle */
    GPIFWFSELECT = 0;  FLOWSTATE = 0;
    EP2GPIFFLGSEL = 2; SYNC();                 /* flag = FULL */
    EP2GPIFPFSTOP = 1; SYNC();
    fifo_reset();
    I2CTL = 0;                                 /* 100 kHz */

    USBCS = 0x0A;                              /* RENUM | DISCON */
    delay_ms(500);
    USBIRQ = 0xFF;
    USBCS = 0x02;                              /* reconnect as ourselves */
}

void main(void)
{
    state = ST_IDLE; end_reason = END_NONE; configuration = 0; starts = 0;
    init();
    for (;;) {
        setup_poll();
        capture_poll();
    }
}
