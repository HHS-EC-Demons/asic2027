# 1-wire controller on uio0, standard and overdrive speed
# queue 0 takes a byte to send, 0xff reads one, and queue 1 gives each byte seen on wire
# 0x100 resets, and gives 1 if a device answers, 0 if none does, 2 if wire stays low
# 0x400 picks standard speed, 0x401 overdrive
.equ TIMES 0
.word TIMES 600 420 3000 30000 4200 25200 # clocks at standard speed
.word TIMES+6 150 61 328 4200 510 2400    # clocks in overdrive
.equ GAP 4              # private words, time between slots
.equ HOLD 5             # sample to end of a slot
.equ RESET 6            # reset pulse
.equ LOOK 7             # release to presence sample
.equ REST 8             # sample to end of a reset

        wire in=uio0 ck=uio0 out=uio0
        mode od lsb
        do 1 { now: dz }
        mov z, TIMES
        jmp pick
loop:   pull x, 0
        do 1 { now: }
        bset x, 8, first
        bset x, 10, speed
        mov z, 8
        jal y, slots
        shr x, 8
reply:  push 1, x
        jmp loop
first:  jal y, reset
        jmp reply
speed:  mov z, TIMES
        bclr x, 0, pick
        add z, 6
pick:   ld q, [z+1]             # start of a slot to release, and release to sample
        ld x, [z]
        st x, [my+GAP]
        ld x, [z+2]
        st x, [my+HOLD]
        ld x, [z+3]
        st x, [my+RESET]
        ld x, [z+4]
        st x, [my+LOOK]
        ld x, [z+5]
        st x, [my+REST]
        jmp loop

# z slots, sends x low bit first and shifts what it reads into top of x
slots:  mov io, x
        ld p, [my+GAP]
        do 1 { p: d0 ; q: put }
        ld p, [my+HOLD]
        shr x, 1
        do 1 { q: get ; p: dz }
        shl p, io, 15
        or x, p
        dec z, slots
        jr y

reset:  ld p, [my+RESET]
        do 1 { now: d0 ; p: dz }
        ld p, [my+LOOK]
        do 1 { p: get }
        mov x, io
        ld p, [my+REST]
        do 1 { p: get }
        xor x, 1
        bset io, 0, done
        mov x, 2
done:   jr y
