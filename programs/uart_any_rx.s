# uart receiver for any rate and format, from ui0 to queue 1
# bit 15 marks a bad stop bit, bit 14 bad parity, 0xa000 is a break
# one thread finds bits and flips net0 in each middle, another collects and checks words
.equ BIT 521            # clocks per bit, up to 1048560
.equ BITS 8             # data bits, 5 to 9
.equ PAR 1              # 1 none, 4 space, 5 mark, 6 even, 7 odd
.equ N BITS+(PAR>>2)    # bits between start and stop
.equ MASK (PAR>>2)*((1<<BITS)+(PAR>>1&1)*((1<<BITS)-1))

        wire in=ui0 ck=ui0 out=net0
        mode lsb
        mov p, BIT%65536
        mov q, BIT//2%65536
        do 1 { now: d0 }
        spawn words
        mov y, BIT//65536
        bne y, 0, slow
        mov h, find
find:   do 1 { fall: }
        do 1 { q: is0 }         # a short dip is no start bit
bits:   do 5 { p: dflip }
        jmp stop-(N-5)
        do 1 { p: dflip }
        do 1 { p: dflip }
        do 1 { p: dflip }
        do 1 { p: dflip }
        do 1 { p: dflip }
stop:   do 1 { p: dflip ; fall: }       # next start may come at once
        do 1 { q: is0 }
        jmp bits

slow:   mov p, BIT//16          # a long bit is 16 ticks
        mov h, again
again:  do 1 { fall: }
        do 8 { p: is0 }
        mov y, N+1
tick:   do 15 { p: }
        do 1 { p: dflip }
        dec y, tick
        jmp again

words:  wire in=ui0 ck=net0
        jmp take+2*(N-5)
take:   do 6 stream { edge: get }
        jmp word
        do 7 stream { edge: get }
        jmp word
        do 8 stream { edge: get }
        jmp word
        do 9 stream { edge: get }
        jmp word
        do 10 stream { edge: get }
        jmp word
        do 11 stream { edge: get }
word:   mov x, io
        mov y, 0xa000
        beq x, 0, out
        par y, x, MASK
        xor y, (PAR>>2)*(PAR&1)
        shl y, 14
        bset x, N, fits
        or y, 0x8000
fits:   and x, (1<<BITS)-1
out:    or x, y
        push 1, x
        jmp word
