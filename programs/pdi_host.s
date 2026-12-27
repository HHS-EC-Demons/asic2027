# programmer for a pdi port of an xmega chip, pdi_clk uo0 which is also its reset, pdi_data uio0
# start of this program enables a port, then queue 0 takes 0 to 0xff to send a byte,
# 0x100 plus a count to read that many bytes, and 0x200 for a break
# queue 1 gives bytes read, with 0x100 added for wrong parity, or 0x200 if nothing came for 320 bits
.equ HALF 30            # half a clock at 1 MHz
.equ READY 600          # data high for 10 us, which turns reset off

        mode lsb
        wire ck=uo0 out=uio0
        mov p, READY
        do 1 { now: d1 c1 ; p: }
        mov p, HALF
        wire ck=uo0 out=net0
        spawn clock
        wire in=uio0 ck=net0 out=uio0
        mov h, start
        do 16 { fall: d1 }
main:   pull x, 0
        bset x, 8, read
        bset x, 9, cut
        par y, x, 0xff
        shl x, 1
        shl y, 9
        or x, y
        or x, 0xc00             # start 0, a byte with low bit first, even parity, 2 stops
        sync
        mov io, x
        do 12 stream { fall: put }
        jmp main

cut:    sync
        do 12 { fall: d0 }
        do 1 { fall: d1 }
        jmp main

read:   sync
        do 1 { fall: dz }
        and z, x, 0xff
byte:   mov y, 20
ones:   do 16 { rise: is1 }
        dec y, ones
        mov x, 0x200
        jmp give
start:  do 9 { rise: get }
        mov x, io
        par y, x, 0x1ff
        and x, 0xff
        shl y, 8
        or x, y
give:   push 1, x
        dec z, byte
        do 2 { fall: }          # stops
        do 1 { fall: d1 }       # an idle bit before a next byte
        jmp main

clock:  do 1 stream now { p: c0 d0 ; p: c1 d1 }
        sync
