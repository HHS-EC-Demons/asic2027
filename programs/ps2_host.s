# ps/2 host, clock uio2, data uio3, both open drain
# queue 0 takes bytes for a device, queue 1 gives bytes from it
# queue 1 also gives 0x100 plus a byte with bad parity, 0x200 for a broken frame
# 0x400 once a device takes a byte, and 0x800 if it does not
.equ HOLD 6100          # clocks to hold clock low before sending, at least 100 us
.equ LIMIT 60000        # clocks a device may take for one step
.equ STILL 12           # clocks, shorter pulses stay out

        mov q, LIMIT
        pin net0, low
        clean net1, uio2, STILL
        clean net2, uio3, STILL
        spawn send
        wire in=net2 ck=net1
        guard net0 high         # our own sending ends any frame
        mov h, listen
listen: mode lsb
        do 1 { fall: is0 }
        mode lsb limit
        mov h, broken
        do 9 { fall: get }
        do 1 { fall: is1 }
        mov h, listen
        mov x, io
        par y, x, 0x1ff
        and x, 255
        beq y, 1, good
        or x, 0x100
good:   push 1, x
        jmp listen
broken: mov h, listen
        guard net0 high
        do 1 { now: }           # a frame cut by our own sending is no error
        mov x, 0x200
        push 1, x
        jmp listen

send:   mode lsb od
        mov p, HOLD
next:   guard off
        wire ck=uio2 out=uio3
        pull x, 0
        par y, x, 255
        xor y, 1
        shl y, 8
        or x, y
        or x, 0x200             # eight bits, odd parity, stop
        pin net0, high
        do 1 { now: c0 }
        do 1 { p: d0 }
        do 1 { now: cz }
        wire in=net2 ck=net1 out=uio3
        mov y, 15               # a device may take 15 ms to start
        mode lsb od limit
        mov h, again
again:  dec y, wait
        jmp none
wait:   mov io, x
        do 1 { fall: put }
        mov h, none
        shr io, x, 1
        do 9 { fall: put }
        do 1 { fall: is0 }      # device pulls data low
        mode lsb od
        mov p, 300
        do 1 { now: }
        do 1 { high: }
        mov p, HOLD
        mov x, 0x400
        jmp tell
none:   mode lsb od
        do 1 { now: dz cz }
        mov x, 0x800
tell:   pin net0, low
        push 1, x
        jmp next
