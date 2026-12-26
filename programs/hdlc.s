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
        do 1 { now: d1 c0 }
flags:  ld x, [READY]           # before a flag, so little is left to do after one
        ld q, [0]
mark:   mov io, 0x7e
        do 8 { p: put c0 ; p: c1 }
        beq x, 0, flags
        mov mode, LSB+NRZI+STUFF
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
        mov x, 0
        sync
        mov mode, LSB+NRZI
        jmp mark
kill:   st zero, [READY]
        mov x, 0
        sync
        mov mode, LSB+NRZI
        mov io, 0xff            # more than six ones
        do 8 { p: put c0 ; p: c1 }
        jmp mark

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
        mov mode, LSB+NRZI+STUFF
        do 8 stream { rise: get }
        jmp skip
six:    mov mode, LSB+NRZI      # sixth one in a row, 0 makes it a flag
        do 1 { rise: get }
        mov z, io
        mov mode, LSB+NRZI+STUFF
        do 8 stream { rise: get }
        jmp judge

locked: wire in=ui0 ck=ui0
        mov p, 2*HALF
        mov q, HALF
        mov h, six2
        st zero, [my+2]
        do 1 { now: }
        mov mode, LSB+NRZI+STUFF+SYNC
        do 8 stream { p: get }
        jmp skip
six2:   mov mode, LSB+NRZI+SYNC
        do 1 { p: get }
        mov z, io
        mov mode, LSB+NRZI+STUFF+SYNC
        do 8 stream { p: get }

judge:  ld y, [my+2]            # bytes since last flag
        beq z, 0, flag
        st zero, [my+2]
        beq y, 0, skip
        mov z, 0x300
        push 1, z
skip:   mov z, io               # until a flag leads to six
        jmp skip
flag:   beq y, 0, fresh
        mov z, 0x200
        blt y, 4, ended
        xor x, 0xf0b8           # what a good crc leaves
        bne x, 0, ended
        mov z, 0x100
ended:  push 1, z
fresh:  mov x, 0xffff
        st zero, [my+2]
byte:   mov z, io
        crc z, 8, slot1
        ld y, [my+2]
        add y, 1
        st y, [my+2]
        blt y, 3, keep
        ld y, [my+1]            # hold back two bytes, they may be a crc
        push 1, y
keep:   ld y, [my]
        st y, [my+1]
        st z, [my]
        jmp byte
