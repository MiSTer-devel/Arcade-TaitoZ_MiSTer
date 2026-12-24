#if !defined (SYSTEM_H)
#define SYSTEM_H 1

#include "tc0100scn.h"
#include "tc0220ioc.h"
#include "tc0510nio.h"
#include "te7750.h"
#include "tc0200obj.h"
#include "tc0360pri.h"
#include "tc0430grw.h"
#include "tc0480scp.h"

#if GAME_FINALB
#define HAS_TC0110PCR 1
#define HAS_TC0220IOC 1
#define HAS_TC0100SCN 1
#define HAS_TC0200OBJ 1

static volatile uint16_t *TC0110PCR_ADDR = (volatile uint16_t *)0x200000;
static volatile uint16_t *TC0110PCR_DATA = (volatile uint16_t *)0x200002;
static volatile uint16_t *TC0110PCR_WHAT = (volatile uint16_t *)0x200004;

static TC0220IOC_Control *TC0220IOC = (TC0220IOC_Control *)0x300000;

static TC0100SCN_Layout *TC0100SCN = (TC0100SCN_Layout *)0x800000;
static TC0100SCN_Control *TC0100SCN_Ctrl = (TC0100SCN_Control *)0x820000;

static TC0200OBJ_Inst *TC0200OBJ = (TC0200OBJ_Inst *)0x900000;

static volatile uint8_t *SYT_ADDR = (volatile uint8_t *)0x320000;
static volatile uint8_t *SYT_DATA = (volatile uint8_t *)0x320002;

#elif GAME_SSI

#define HAS_TC0260DAR 1
#define HAS_TC0220IOC 1
#define HAS_TC0100SCN 1
#define HAS_TC0200OBJ 1

static volatile uint16_t *TC0260DAR = (volatile uint16_t *)0x300000;

static TC0100SCN_Layout *TC0100SCN = (TC0100SCN_Layout *)0x600000;
static TC0100SCN_Control *TC0100SCN_Ctrl = (TC0100SCN_Control *)0x620000;

static TC0220IOC_Control *TC0220IOC = (TC0220IOC_Control *)0x100000;

static TC0200OBJ_Inst *TC0200OBJ = (TC0200OBJ_Inst *)0x800000;

static volatile uint8_t *SYT_ADDR = (volatile uint8_t *)0x320000;
static volatile uint8_t *SYT_DATA = (volatile uint8_t *)0x320002;

#elif GAME_QJINSEI

#define HAS_TC0260DAR 1
#define HAS_TC0360PRI 1
#define HAS_TC0220IOC 1
#define HAS_TC0100SCN 1
#define HAS_TC0200OBJ 1

static volatile uint16_t *TC0260DAR = (volatile uint16_t *)0x700000;

static TC0100SCN_Layout *TC0100SCN = (TC0100SCN_Layout *)0x800000;
static TC0100SCN_Control *TC0100SCN_Ctrl = (TC0100SCN_Control *)0x820000;

static TC0220IOC_Control *TC0220IOC = (TC0220IOC_Control *)0xb00000;
static TC0360PRI_Control *TC0360PRI = (TC0360PRI_Control *)0xa00000;

static TC0200OBJ_Inst *TC0200OBJ = (TC0200OBJ_Inst *)0x900000;

static volatile uint8_t *SYT_ADDR = (volatile uint8_t *)0x200000;
static volatile uint8_t *SYT_DATA = (volatile uint8_t *)0x200002;

#elif GAME_DRIFTOUT

#define HAS_TC0260DAR 1
#define HAS_TC0360PRI 1
#define HAS_TC0430GRW 1
#define HAS_TC0220IOC 1
#define HAS_TC0100SCN 1
#define HAS_TC0200OBJ 1

static volatile uint16_t *TC0260DAR = (volatile uint16_t *)0x700000;

static TC0100SCN_Layout *TC0100SCN = (TC0100SCN_Layout *)0x800000;
static TC0100SCN_Control *TC0100SCN_Ctrl = (TC0100SCN_Control *)0x820000;

static TC0430GRW_Control *TC0430GRW_Ctrl = (TC0430GRW_Control *)0x402000;
static uint16_t *TC0430GRW = (uint16_t *)0x400000;

static TC0220IOC_Control *TC0220IOC = (TC0220IOC_Control *)0xb00000;
static TC0360PRI_Control *TC0360PRI = (TC0360PRI_Control *)0xa00000;

static TC0200OBJ_Inst *TC0200OBJ = (TC0200OBJ_Inst *)0x900000;

static volatile uint8_t *SYT_ADDR = (volatile uint8_t *)0x200000;
static volatile uint8_t *SYT_DATA = (volatile uint8_t *)0x200002;

#elif GAME_DEADCONX

#define HAS_TC0260DAR 1
#define HAS_TC0360PRI 1
#define HAS_TC0480SCP 1
#define HAS_TE7750 1
#define HAS_TC0200OBJ 1

static volatile uint16_t *TC0260DAR = (volatile uint16_t *)0x600000;

static TC0480SCP_Layout *TC0480SCP = (TC0480SCP_Layout *)0x400000;
static TC0480SCP_Control *TC0480SCP_Ctrl = (TC0480SCP_Control *)0x430000;

static TC0430GRW_Control *TC0430GRW_Ctrl = (TC0430GRW_Control *)0x402000;
static uint16_t *TC0430GRW = (uint16_t *)0x400000;

static TE7750_Control *TE7750 = (TE7750_Control *)0x700000;
static TC0360PRI_Control *TC0360PRI = (TC0360PRI_Control *)0x500001;

static TC0200OBJ_Inst *TC0200OBJ = (TC0200OBJ_Inst *)0x200000;

static volatile uint8_t *SYT_ADDR = (volatile uint8_t *)0xa00000;
static volatile uint8_t *SYT_DATA = (volatile uint8_t *)0xa00002;

#elif GAME_SCI

// Special Criminal Investigation (Taito Z)
#define HAS_PALETTE_RAM 1
#define HAS_TC0370MSO 1
#define HAS_TC0220IOC 1
#define HAS_TC0100SCN 1
#define HAS_SUB_CPU 1
#define VBLANK_IRQ4 1

// Screen is 320x240, F2 games are 320x224
#define SCREEN_ROWS 30

// xBBBBBGGGGGRRRRR, 4096 entries, directly mapped
static volatile uint16_t *PALETTE_RAM = (volatile uint16_t *)0x800000;

static TC0100SCN_Layout *TC0100SCN = (TC0100SCN_Layout *)0xa00000;
static TC0100SCN_Control *TC0100SCN_Ctrl = (TC0100SCN_Control *)0xa20000;

static TC0220IOC_Control *TC0220IOC = (TC0220IOC_Control *)0x200000;
static volatile uint16_t *STEER_LOW = (volatile uint16_t *)0x200018;
static volatile uint16_t *STEER_HIGH = (volatile uint16_t *)0x20001a;

// bit 0: release sub CPU from reset, bits 6 & 7: lamp and vibration outputs
static volatile uint16_t *CPUA_CTRL = (volatile uint16_t *)0x400000;

static volatile uint16_t *SPRITE_RAM = (volatile uint16_t *)0xc00000;
static volatile uint16_t *SPRITE_FRAME = (volatile uint16_t *)0xc08000;
#define SPRITE_RAM_SIZE 0x4000

// Two of these make a car, the second one is flipped
#define SPRITE_CAR 0x04db

// Only the sub CPU has access to it
#define ROAD_RAM 0xa00000

static volatile uint8_t *SYT_ADDR = (volatile uint8_t *)0x420001;
static volatile uint8_t *SYT_DATA = (volatile uint8_t *)0x420003;

#elif GAME_DBLAXLE

// Double Axle (Taito Z)
#define HAS_PALETTE_RAM 1
#define HAS_TC0370MSO 1
#define HAS_TC0510NIO 1
#define HAS_TC0480SCP 1
#define HAS_SUB_CPU 1
#define VBLANK_IRQ4 1

#define SCREEN_ROWS 30

static volatile uint16_t *PALETTE_RAM = (volatile uint16_t *)0x800000;

static TC0480SCP_Layout *TC0480SCP = (TC0480SCP_Layout *)0xa00000;
static TC0480SCP_Control *TC0480SCP_Ctrl = (TC0480SCP_Control *)0xa30000;

static TC0510NIO_Control *TC0510NIO = (TC0510NIO_Control *)0x400000;
static volatile uint16_t *STEER_HIGH = (volatile uint16_t *)0x400018;
static volatile uint16_t *STEER_LOW = (volatile uint16_t *)0x40001a;

static volatile uint16_t *CPUA_CTRL = (volatile uint16_t *)0x600000;

static volatile uint16_t *SPRITE_RAM = (volatile uint16_t *)0xc00000;
static volatile uint16_t *SPRITE_FRAME = (volatile uint16_t *)0xc08000;
#define SPRITE_RAM_SIZE 0x4000
#define SPRITE_CAR 0x04be

#define ROAD_RAM 0x300000

static volatile uint8_t *SYT_ADDR = (volatile uint8_t *)0x620001;
static volatile uint8_t *SYT_DATA = (volatile uint8_t *)0x620003;

#else

#error "No GAME_* defined"

#endif

#if !defined(SCREEN_ROWS)
#define SCREEN_ROWS 28
#endif

extern volatile uint32_t vblank_count;
extern volatile uint32_t dma_count;

void wait_vblank();
void wait_dma();

#endif
