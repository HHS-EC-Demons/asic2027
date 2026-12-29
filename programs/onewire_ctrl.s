# 1-wire controller on uio0, standard and overdrive speed
# queue 0 takes a byte to send, 0xff reads one, and queue 1 gives each byte seen on wire
# 0x100 resets, and gives 1 if a device answers, 0 if none does, 2 if wire stays low
# 0x400 picks standard speed, 0x401 overdrive
# 0x2f0 finds every device, giving 1 and 4 words of rom for each, or 2 for a bad crc, then 0
# search needs polynomial 0x8c in slot 1
.equ TIMES 0
.word TIMES 600 420 3000 30000 4200 25200 # clocks at standard speed
.word TIMES+6 150 61 328 4200 510 2400    # clocks in overdrive
.equ GAP 4              # private words, time between slots
.equ HOLD 5             # sample to end of a slot
.equ RESET 6            # reset pulse
.equ LOOK 7             # release to presence sample
.equ REST 8             # sample to end of a reset
.equ LAST 9             # place of last 0 taken where both were possible, from 1
.equ ZERO 10            # same for this pass
.equ PLACE 11
.equ CMD 12
.equ STILL 4            # 67 ns, shorter pulses stay out

        clean net0, uio0, STILL
        wire in=net0 ck=net0 out=uio0
        mode od lsb
        do 1 { now: dz }
        mov z, TIMES
        jmp pick
loop:   pull x, 0
        do 1 { now: }
        bset x, 8, first
        bset x, 9, search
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

reset:  ld p, [my+GAP]
        do 1 { now: ; p: d0 }
        ld p, [my+RESET]
        do 1 { p: dz }
        ld p, [my+LOOK]
        do 1 { p: get }
        mov x, io
        ld p, [my+REST]
        do 1 { p: get }
        xor x, 1
        bset io, 0, done
        mov x, 2
done:   jr y

search: and x, 255
        st x, [my+CMD]
        mov x, 0
        st x, [my+LAST]
again:  jal y, reset
        bne x, 1, none
        ld x, [my+CMD]
        mov z, 8
        jal y, slots
        mov x, 0
        st x, [my+PLACE]
        st x, [my+ZERO]
bit:    mov x, 3                # read a bit, then its inverse
        mov z, 2
        jal y, slots
        shr x, 14
        beq x, 3, none          # nobody answers
        ld p, [my+PLACE]
        shr z, p, 4
        ld y, [my+z]            # low bit is what last pass took here
        bne x, 0, take          # all devices agree
        add p, 1
        ld z, [my+LAST]
        sub z, p
        mov x, 1
        beq z, 0, take          # other branch this time
        mov x, 0
        bset z, 15, keep        # new branch, 0 first
        and x, y, 1             # same way as last pass
        bset x, 0, take
keep:   st p, [my+ZERO]
take:   and x, 1
        shr y, 1
        shl p, x, 15
        or y, p
        ld p, [my+PLACE]
        shr z, p, 4
        st y, [my+z]
        add p, 1
        st p, [my+PLACE]
        mov z, 1
        jal y, slots            # devices with another bit drop out
        ld p, [my+PLACE]
        bne p, 64, bit
        mov x, 0
        mov y, 0
        mov z, 0
sum:    ld p, [my+z]
        crc p, 8, slot1
        shr p, 8
        crc p, 8, slot1
        add z, 1
        bne z, 4, sum
        mov y, 1
        beq x, 0, good
        mov y, 2
good:   push 1, y
        mov z, 0
give:   ld x, [my+z]
        push 1, x
        add z, 1
        bne z, 4, give
        ld x, [my+ZERO]
        st x, [my+LAST]
        bne x, 0, again
none:   mov x, 0
        jmp reply
