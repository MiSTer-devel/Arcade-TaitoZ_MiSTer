MEMORY
{
  rom      (rx)  : ORIGIN = 0x00000000, LENGTH = 0x00040000
  ram      (rwx) : ORIGIN = 0x00200000, LENGTH = 0x00003600
}

STACK_SIZE = 0x1000;

SECTIONS
{
    .text :
    {
        KEEP(*(.vectors .vectors.*));
        *(.text .text.*);
        *(.rodata .rodata.*);
        . = ALIGN(4);
        _sctors = .;
        KEEP(*(SORT(.ctors.*)));
        KEEP(*(.ctors));
        _ectors = .;
        _etext = .;
    } > rom

    . = .;

    .bss (NOLOAD) :
    {
        _sbss = . ;
        *(.bss .bss.*)
        *(COMMON)
        . = ALIGN(2);
        _ebss = . ;
    } > ram

    .data :
    {
        _sdata = .;
        *(.data*);
        . = ALIGN(2);
        _edata = .;
    } > ram AT >rom

    .stack (NOLOAD):
    {
        . = ALIGN(2);
        _sstack = .;
        . = . + STACK_SIZE;
        . = ALIGN(2);
        _estack = .;
    } > ram

    . = ALIGN(2);
    _end = . ;
}
