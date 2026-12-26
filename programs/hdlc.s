# hdlc and sdlc framing, start any of these
#   send    data uo0, clock uo1, bytes from queue 0 with 0x100 on a last byte, or 0x200 to abort there
#   clocked data ui0, clock ui1, samples on a rising clock
#   locked  data ui0 without a clock, needs nrzi
# receivers give bytes without their crc on queue 1, then 0x100 good, 0x200 bad crc, 0x300 aborted
# polynomial slot 1 must hold 0x8408
.equ HALF 30            # half a bit in clocks
.equ NRZI 0             # 16 turns it on
.equ LSB 8
.equ SYNC 128
.equ STUFF 5*512
.equ READY 160          # not 0 while a frame waits at word 0

send:   st zero, [READY]
        spawn feed
        wire ck=uo1 out=uo0
        mov mode, LSB+NRZI
        mov p, HALF
        mov y, 0                # high half of a short crc
        do 1 { now: d1 c0 }
flags:  mov io, 0x7e
        do 8 { p: put c0 ; p: c1 }
        ld x, [READY]
        beq x, 0, flags
        mov mode, LSB+NRZI+STUFF
        ld q, [0]
        mov io, q
        do 8 stream { p: put c0 ; p: c1 }
        mov z, 0
        mov x, 0xffff
next:   crc q, 8, slot1
        bset q, 8, last
        bset q, 9, kill
        add z, 1
        ld q, [z]
        mov io, q
        jmp next
last:   xor x, 0xffff
        mov io, x
        shr x, 8
        mov io, x
        st zero, [READY]
        sync
        mov mode, LSB+NRZI
        jmp flags
kill:   st zero, [READY]
        sync
        mov mode, LSB+NRZI
        mov io, 0xff            # more than six ones
        do 8 { p: put c0 ; p: c1 }
        jmp flags

feed:   mov z, 0
fill:   pull x, 0
        st x, [z]
        add z, 1
        and z, 127
        and x, 0x300
        beq x, 0, fill
        st x, [READY]
full:   ld x, [READY]
        bne x, 0, full
        jmp feed

clocked: wire in=ui0 ck=ui1
        mov h, six
        st zero, [my+2]
        mov y, 0
        mov mode, LSB+NRZI+STUFF
        do 8 stream { rise: get }
        jmp fresh
