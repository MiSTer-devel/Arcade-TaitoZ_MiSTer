#if !defined(TC0510NIO_H)
#define TC0510NIO_H 1

#include <stdint.h>

// The address lines are swapped on Taito Z boards: register n is word n ^ 1
typedef volatile struct TC0510NIO_Control
{
    uint8_t _pad0;
    uint8_t sw_b;       // 1

    uint8_t _pad1;
    union
    {
        uint8_t sw_a;       // 0
        uint8_t watchdog;
    };

    uint8_t _pad2;
    uint8_t in1;        // 3

    uint8_t _pad3;
    uint8_t in0;        // 2

    uint8_t _pad4;
    uint8_t unk5;       // 5

    uint8_t _pad5;
    uint8_t coin;       // 4

    uint8_t _pad6;
    uint8_t in2;        // 7

    uint8_t _pad7;
    uint8_t unk6;       // 6
} TC0510NIO_Control;

_Static_assert(sizeof(TC0510NIO_Control) == 0x10, "TC0510NIO_Control mismatch");

#endif
