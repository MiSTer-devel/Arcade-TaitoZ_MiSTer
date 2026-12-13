| How the sub CPU returns its results to the main CPU.
|
| The only path is the shared RAM, which might be faulty. Every bit of the
| report is stored as a whole word of 0000 or FFFF and the report is repeated
| through all of the shared RAM. The reader uses one byte lane at a time and
| takes a majority vote, so it can cope with a dead chip or a few bad bits.
|
| Report: magic, (bits, count, first address) x 3, road probe, checksum
| The road probe has a bit set for each data bit of the road RAM that could be
| changed, so it is zero if the CPU is not able to read the road RAM.
| The checksum makes the sum of all words zero.

    .equ REPORT_MAGIC,  0x53c1
    .equ REPORT_WORDS,  12
    .equ REPORT_SIZE,   (REPORT_WORDS * 32)
    .equ REPORT_COPIES, (0x4000 / REPORT_SIZE)
