# ps/2 keyboard or mouse side, clock uio2, data uio3, both open drain
# queue 0 takes bytes for a host, queue 1 gives bytes from it, plus 0x100 if parity was bad
.equ LOW 2400           # clocks our clock stays low, 30 to 50 us
.equ QUARTER 1200       # half of its high time
.equ BOX 0

        mov x, 0
        st x, [BOX]
        spawn feed
        mode lsb od
        mov p, LOW
        mov q, QUARTER
        mov h, stop
stop:   wire in=uio2 ck=uio2 out=uio3
        do 1 { now: dz cz }
idle:   mov x, pins
        bclr x, 2, idle         # host holds clock low
        bclr x, 3, listen       # clock high and data low, host wants to send
        ld x, [BOX]
        beq x, 0, idle
        do 1 { now: is1 }
        do 3 { q: is1 }         # clock has to rest for 50 us, and a host holds it low for 100
        mov x, pins
        bclr x, 3, idle
        ld x, [BOX]
        par y, x, 0x1fe
        xor y, 1
        shl y, 9
        or x, y                 # start, eight bits, odd parity, stop
        mov z, 11
bit:    mov io, x
        mov h, held
        do 1 { q: put }
        do 1 { q: is1 c0 }
sent:   do 1 { p: cz }
        shr x, 1
        dec z, bit
        mov x, 0
        st x, [BOX]
        mov h, stop
        do 2 { p: }
        jmp idle

held:   mov h, stop             # a host may hold clock low to stop us, then this byte goes again
        do 1 { now: is1 c0 }    # after a short pulse it is high again by now
        jmp sent

listen: wire in=uio3 ck=uio2 out=uio3
        do 1 { now: is0 ; p: is0 c0 }   # a short pulse is no request
        do 9 { p: cz ; p: get c0 }      # a host may move data soon after a rise, so take each bit at a next fall
        mov x, io               # eight bits and parity
        do 1 { p: cz ; q: d0 }  # taken
        do 1 { q: c0 ; p: cz }
        do 1 { q: dz }
        par y, x, 0x1ff
        and x, 255
        beq y, 1, good
        or x, 0x100
good:   push 1, x
        do 1 { p: }
        jmp stop

feed:   pull x, 0               # one byte waits in shared memory where idle can see it
        shl x, 1
        or x, 0x400
        st x, [BOX]
full:   ld x, [BOX]
        bne x, 0, full
        jmp feed
