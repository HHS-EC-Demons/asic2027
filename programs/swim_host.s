# host for a stm8 debug wire, swim uio0 with a pull up, nrst uo0
# queue 0 takes 0 for a system reset, 1 to read or 2 to write, then a count of bytes and 3 bytes of an address
# with high one first, and a write takes its bytes after these
# 0x100 wakes a sleeping port and 0x200 resets one, both give clocks of its sync pulse in queue 1, about 960
# 0x400 and 0x401 pick low or high speed, 0x800 and 0x801 set nrst
# queue 1 gives bytes read, then 0x100 if all went well
# 0x101 there means a chip said no each time, 0x102 no answer, and then words below 0x100 are dropped
.equ HALF 30000         # 500 us
.equ UNIT 15            # 2 swim clocks of 125 ns, low part of a 1
.equ TRIES 1000         # a chip says no while a byte is being written
.equ WAIT 60000         # 1 ms
.equ PACE 0             # end of a 1 to end of a 0
.equ LOOK 1             # start of a bit to its sample
.equ REST 2             # sample to next bit
.equ PACES 3
.equ LOOKS 5
.equ RESTS 7
.equ CODES 9            # start bit 0, a command with high bit first, parity
.equ KIND 12
.equ LEFT 13
.equ FRAME 14
.equ SIZE 15
.equ TRY 16
.word PACE 135 64 109
.word PACES 135 45
.word LOOKS 64 34       # a 0 is low for 9 of 22 clocks or more, or for 5 of 10
.word RESTS 109 45
.word CODES 0x00 0x18 0x14

        mode od lsb limit
        wire in=uio0 ck=uio0 out=uio0
        mov h, silent
        do 1 { now: dz }
main:   pull x, 0
some:   bset x, 8, wake
        bset x, 9, again
        bset x, 10, speed
        bset x, 11, nrst
        st x, [KIND]
        mov z, x
        ld x, [z+CODES]
        mov z, 5
        jal y, send
        ld x, [KIND]
        beq x, 0, good
        pull x, 0
        st x, [LEFT]
        jal y, byte
        pull x, 0
        jal y, byte
        pull x, 0
        jal y, byte
        pull x, 0
        jal y, byte
        ld x, [KIND]
        beq x, 1, read
write:  pull x, 0
        jal y, byte
        jal y, count
        jmp write

read:   mov q, WAIT
        do 1 { fall: }                  # start bit 1
begun:  ld p, [LOOK]
        mov q, WAIT
        do 9 { fall: ; p: get }         # a byte with high bit first, parity
        mov x, io
        par z, x, 0x1ff
        xor z, 1
        mov io, z
        ld p, [REST]
        mov q, UNIT
        do 1 { p: d0 ; q: put }         # 1 is an ack
        beq z, 1, right
        ld p, [PACE]
        mov q, WAIT
        do 1 { p: dz ; fall: }
        jmp begun                       # this byte comes again
right:  rev x, x, 8
        push 1, x
        jal y, count
        jmp read

count:  ld x, [LEFT]
        sub x, 1
        st x, [LEFT]
        bne x, 0, back
good:   mov x, 0x100
give:   push 1, x
        jmp main
silent: mov x, 0x102
lost:   push 1, x
drop:   pull x, 0
        blt x, 0x100, drop
        jmp some

byte:   rev x, x, 8
        par z, x, 0xff
        shl x, 1
        shl z, 9
        or x, z
        mov z, 10
# sends z bits of x until a chip answers 1
send:   st x, [FRAME]
        st z, [SIZE]
        mov p, TRIES
        st p, [TRY]
once:   ld p, [PACE]
        do 1 { high: }
        ld x, [FRAME]
        ld z, [SIZE]
        mov q, UNIT
        do 1 { now: }
bit:    mov io, x
        do 1 { q: d0 ; q: put }
        shr x, 1
        dec z, more
        mov q, WAIT
        do 1 { p: dz ; fall: }  # start of its answer
        ld p, [LOOK]
        do 1 { p: get }
        bset io, 0, back
        ld x, [TRY]
        sub x, 1
        st x, [TRY]
        bne x, 0, once
        mov x, 0x101
        jmp lost
more:   do 1 { p: dz }
        jmp bit
back:   jr y

wake:   mov p, 128*UNIT/2       # low for 16 us
        do 1 { now: d0 ; p: dz }
        mov p, HALF             # 4 periods at 1 khz, 4 at 2 khz
        do 4 { p: d0 ; p: dz }
        mov p, HALF/2
        do 4 { p: d0 ; p: dz }
        jmp pulse
again:  mov p, 128*UNIT/2
        do 1 { now: d0 ; p: dz }
pulse:  mov q, WAIT
        do 1 { fall: }
        mov x, t
        do 1 { rise: }
        sub x, t, x
        jmp give

speed:  and z, x, 1
        ld x, [z+PACES]
        st x, [PACE]
        ld x, [z+LOOKS]
        st x, [LOOK]
        ld x, [z+RESTS]
        st x, [REST]
        jmp main
nrst:   bset x, 0, free
        pin uo0, low
        jmp main
free:   pin uo0, high
        jmp main
