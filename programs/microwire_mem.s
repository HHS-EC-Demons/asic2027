# 93c46 memory in 16 bit form, cs uio0, di uio1, do uio2, sk uio3, 64 words at data words 0 to 63
.equ BUSY 60000         # clocks a write takes
.equ EN 64              # 1 after a write enable
.equ STATE 65           # 1 while a write runs, 2 when it is over, 0 after next start bit
.word EN 0 0

        mov p, 0                # no wait after a rise of select
        wire ck=uio0 out=uio2
        spawn letgo
        spawn status

start:  guard off
        wire ck=uio0
        mov h, hunt
        do 1 { high: }                  # select, which may have come already
        wire in=uio1 ck=uio3 out=uio2
hunt:   do 1 { rise: is1 }              # zeros before a start bit do not count
        guard uio0 low
        mov h, start
        ld y, [STATE]
        beq y, 1, rest                  # busy
        do 1 { now: dz }
        st zero, [STATE]
        do 8 { rise: get }              # 2 bits of opcode, 6 of address
        mov x, io
        and z, x, 63
        shr x, 4
        bset x, 3, read
        beq x, 2, clear
        beq x, 1, all
        bset x, 2, write
        shr x, 1                        # 3 enables writes, 0 disables
        st x, [EN]
        jmp rest

read:   bset x, 2, erase
        do 1 { now: d0 }
again:  ld io, [z]
        do 16 { rise: put }
        add z, 1
        and z, 63
        jmp again

all:    do 16 { rise: get }
        mov q, 64
        mov z, 0
        mov y, io
        jmp ready
write:  do 16 { rise: get }
        mov q, 1
        mov y, io
        jmp ready
erase:  mov q, 1
        jmp ones
clear:  mov q, 64
        mov z, 0
ones:   mov y, 0xffff
ready:  ld x, [EN]
        beq x, 0, rest
        mov h, save                     # select falling starts a write
rest:   do 16 { rise: }
        jmp rest
save:   guard off
        mov x, 1
        st x, [STATE]
        spawn timer
fill:   st y, [z]
        add z, 1
        dec q, fill
        jmp start

timer:  mov p, BUSY
        do 1 { now: ; p: }
        mov x, 2
        st x, [STATE]
        halt

letgo:  do 1 stream { fall: dz }
        sync

# shows busy as 0 and ready as 1 while selected
status: do 1 { rise: }
        ld y, [STATE]
        beq y, 0, status
        do 1 { now: d0 }
poll:   mov x, pins
        bclr x, 0, status
        ld y, [STATE]
        beq y, 1, poll
        beq y, 0, status
        do 1 { now: d1 }
        jmp status
