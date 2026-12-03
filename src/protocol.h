/* SPDX-License-Identifier: AGPL-3.0-only */
/* Host-visible protocol. Keep in step with PROTOCOL.md. */
#ifndef PROTOCOL_H
#define PROTOCOL_H
#define PROTO_VERSION 1
#define FW_MAJOR 0
#define FW_MINOR 1

#define REQ_GET_INFO    0xC0  /* IN  12 bytes */
#define REQ_START       0xC1  /* OUT no data, wValue = sample period in 48 MHz clocks */
#define REQ_STOP        0xC2  /* OUT no data, wValue bit 0 = discard buffered data */
#define REQ_GET_STATUS  0xC3  /* IN  4 bytes */
#define REQ_READ_EEPROM 0xC4  /* IN  wValue = address, wLength = 1..64 */

#define CLOCKS_MIN 2
#define CLOCKS_MAX 1537       /* 6 delay states x 256, plus the decision state */

#define ST_IDLE     0
#define ST_RUNNING  1
#define ST_DRAINING 2         /* sampling over, end packet not queued yet */

#define END_NONE    0
#define END_STOPPED 1         /* host sent STOP */
#define END_OVERRUN 2         /* EP2 filled; samples up to that point are contiguous */
#define END_RESET   3         /* bus reset, (re)configuration or discard */
#endif
