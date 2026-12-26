# usb full speed listener, d+ uio0, d- uio1, 5 clocks per bit
# queue 1 gives two words per packet, where it starts and its length in bytes, plus 0x8000 if it is bad
# packets fill a ring of words 256 to 511, one byte per word, from pid to crc
# polynomial slot 0 must hold 0x14 for crc 5, slot 1 holds 0xa001 for crc 16 after reset
.equ CODED 8+16+6*512   # mode lsb nrzi stuff=6
.equ SYNC 128
.equ END 0
.equ LAST 0x100         # marks end of a packet on queue 3

        spawn keep
        wire in=uio0 ck=uio1
        spawn watch
        mov h, next
next:   mov p, 22               # from bit 4 of a sync to middle of a first pid bit
        mov q, 14
        do 1 { rise: }          # d- rises at bits 0, 2, 4 and 6 of a sync
        mode limit
        do 2 { rise: get }
        mov mode, CODED
        do 8 stream { p: get ispair }
        mov p, 5
        mov q, 2
        mov mode, CODED+SYNC    # by now bit 6 has begun, and bit 7 begins without an edge
        mov y, io
        mov y, io
        xor y, 1                # first bit was held against j, not k
byte:   push 3, y
        mov y, io
        jmp byte

watch:  mov h, low              # both wires low end a packet, or an error inside it
        mov p, 4
        do 1 { now: }
        do 16 stream { p: ispair }
        sync
low:    mov y, LAST
        push 3, y
        mov p, 14
        do 1 { p: }
        jmp watch

keep:   mov z, 256
fresh:  mov q, z
        mov y, 0
        mov x, 0xffff
        pull p, 3
