# host for jtag over two wires, format oscan1, tckc uo0, tmsc uio0 which a bus keeper holds when nobody drives
# queue 0 takes a bit count from 1 to 8191, plus 0x4000 for an ir scan, then its bits in words, low bit first
# 0x8000 alone wakes a chip and resets its taps, queue 1 gives bits read, and each scan ends in run test idle
.equ HALF 15            # half of tckc at 2 MHz, 3 of its cycles make one tck cycle
.equ CODE 0x08c         # 4 bits 1100 for online, 1000 for oscan1, and a check of 0000 like common probes send

        mode lsb
        wire in=uio0 ck=uo0 out=uio0
        mov p, HALF
        do 1 { now: c0 }
next:   pull z, 0
        bset z, 15, wake
        mov y, 0b1001           # select dr, capture, shift
        bclr z, 14, go
        mov y, 0b10011          # select dr, select ir, capture, shift
go:     jal q, moves
        and z, 0x3fff
word:   pull y, 0
        mov q, 16
bit:    xor x, y, 1
        and x, 1                # inverse of tdi, then tms
        bne z, 1, more
        or x, 2                 # last bit leaves shift
more:   mov io, x
hold:   mov x, t                # tckc stays high for HALF or longer
        sub x, now, x
        blt x, HALF, hold
        do 2 now { p: c0 put ; p: c1 }
        do 1 { p: c0 dz ; p: c1 get }
        shr y, 1
        shl x, io, 15
        or y, x                 # tdo comes in at its top
        dec z, on
        sub q, 1
        shr y, q                # moves bits read down to bit 0
        push 1, y
        mov y, 0b101            # update, idle
        jal q, moves
        jmp next
on:     dec q, bit
        push 1, y
        jmp word

# one tck cycle for each bit of y, which are tms with low one first and end at a last 1
moves:  and x, y, 1
        shl x, 1
        mov io, x
rest:   mov x, t
        sub x, now, x
        blt x, HALF, rest
        do 2 now { p: c0 put ; p: c1 }
        do 1 { p: c0 dz ; p: c1 }
        shr y, 1
        bne y, 1, moves
        jr q

# tmsc moves while tckc is high, 10 times for a reset and 6 times to pick a chip
wake:   mov x, t
        sub x, now, x
        blt x, HALF, wake
        do 1 now { p: c0 d0 ; p: c1 }
        do 5 { p: d1 ; p: d0 }
        do 4 { p: c0 ; p: c1 }
        do 3 { p: d1 ; p: d0 }
        mov io, CODE
        do 12 { p: c0 put ; p: c1 }
        mov y, 0b1011111
        jal q, moves
        jmp next
