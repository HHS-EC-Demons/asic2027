# playstation controller port, att uio0, cmd uio1, dat uio2, clk uio3, ack uio4, low bit first
# queue 0 takes a byte, plus 0x100 on last byte of a frame, queue 1 gives each byte read
# a byte with no ack in LIMIT clocks ends a frame and adds 0x100 to what was read
.equ HALF 120           # clocks, 250 kHz
.equ LIMIT 6000

        pin uio0, high
        mov p, HALF
        wire in=uio2 ck=uio3 out=uio1
        do 1 { now: d1 c1 }
next:   pull x, 0
        pin uio0, low
        do 1 { now: ; p: }
byte:   mode lsb
        wire in=uio2 ck=uio3 out=uio1
        do 1 { now: ; p: }
        mov io, x
        do 8 { p: put c0 ; p: get c1 }
        and y, io, 255
        bset x, 8, last
        mov h, none
        mode limit
        mov q, LIMIT
        wire ck=uio4
        do 1 { fall: }
        push 1, y
        pull x, 0
        jmp byte
none:   or y, 0x100
last:   push 1, y
        mode
        do 1 { now: ; p: }
        pin uio0, high
        wire out=uio1
        do 1 { now: d1 ; p: }
        jmp next
