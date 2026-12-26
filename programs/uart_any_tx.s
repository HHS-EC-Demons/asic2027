# uart transmitter for any rate and format, words from queue 0 to uo0
# a word with bit 15 set goes out raw, so 0x8000 is a break and 0x9fff ends it
.equ BIT 521            # clocks per bit, up to 1048560
.equ BITS 8             # data bits, 5 to 9
.equ PAR 1              # 1 none, 4 space, 5 mark, 6 even, 7 odd
.equ STOP 1             # stop bits
.equ LEN 1+BITS+(PAR>>2)+STOP

        wire out=uo0
        mode lsb
        mov p, (BIT-1)%65536    # each bit is p clocks and one more
        mov z, BIT//65536
        do 1 { now: d1 }
        beq z, 0, loop
        mov p, BIT//16          # a long bit is 16 ticks
loop:   pull x, 0
        bset x, 15, raw
        par y, x, (PAR>>1&1)*0xffff
        xor y, PAR&1            # with no parity this is a first stop bit
        shl y, BITS
        or x, y
        or x, (0xfffe<<BITS)&0xffff
        shl x, 1                # start bit
raw:    bne z, 0, slow
        mov io, x
        bset stat, 2, loop      # a running burst takes it with no gap
        idle                    # a word written just as a burst ends is lost, so write again
        mov io, x
        jmp burst+2*(LEN-7)
burst:  do 7 stream { now: put ; p: }
        jmp loop
        do 8 stream { now: put ; p: }
        jmp loop
        do 9 stream { now: put ; p: }
        jmp loop
        do 10 stream { now: put ; p: }
        jmp loop
        do 11 stream { now: put ; p: }
        jmp loop
        do 12 stream { now: put ; p: }
        jmp loop
        do 13 stream { now: put ; p: }
        jmp loop

slow:   mov y, LEN
next:   mov io, x
        do 1 { now: put }
        do 16 { p: }
        shr x, 1
        dec y, next
        jmp loop
