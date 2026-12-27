# sega maple bus, a on uio0 and b on uio1, wires which take turns as clock and rest high
# start at port or at pad, bytes of a packet are size in words of 4 bytes, sender, receiver, command, data
#   port   queue 0 takes packets to send, their checksum is made here
#          queue 1 gives each packet heard, then 0x100, or 0x200 if its checksum is wrong or bytes are missing
#   pad    a main device which finds its answers in ROWS
.equ STEP 10            # clocks from an edge on one wire to an edge on another, 3 steps a bit make 2 mbit/s
.equ GAP 12000          # 200 us, a device may pause for 130 us inside a packet
.equ REST 3000          # 50 us before an answer
.equ OF_A 0             # 12 steps of a for 4 bits of data
.equ OF_B 16            # and those of b
.equ ODD 32             # 4 bits as bits 7, 5, 3 and 1
.word OF_A 0x861 0x867 0x861 0x867 0x9e1 0x9e7 0x9e1 0x9e7 0x861 0x867 0x861 0x867 0x9e1 0x9e7 0x9e1 0x9e7
.word OF_B 0x30c 0x30c 0x33c 0x33c 0x30c 0x30c 0x33c 0x33c 0xf0c 0xf0c 0xf3c 0xf3c 0xf0c 0xf0c 0xf3c 0xf3c
.word ODD 0x00 0x02 0x08 0x0a 0x20 0x22 0x28 0x2a 0x80 0x82 0x88 0x8a 0xa0 0xa2 0xa8 0xaa
# command, command to answer with, and address of a size with its data behind, two bytes in each word
.equ ROWS 48
.word ROWS 0x01 0x05 INFO  0x09 0x08 STATE  0x100 0xfd NONE
.equ NONE 57
.equ STATE 58           # function 1, then buttons, triggers and sticks
.equ INFO 65            # function 1, then 27 words about this device
.word NONE 0
.word STATE 3
.word INFO 28

pad:    spawn reply
port:   pin net0, low           # high while this chip sends, so nobody listens
        pin net2, low           # high while a packet arrives
        spawn send
        spawn wavea
        spawn waveb
        spawn even

# waits for a start, which is four falls of b while a is low
start:  guard off
        mode inv_ck
        wire ck=net0
        mov p, 1
        do 1 { now: }
        do 1 { high: }
        guard net0 high
        mode
        mov h, start
        mov q, GAP
        wire in=uio0 ck=uio1
        do 4 { fall: is0 }
        mode limit
        wire in=uio1 ck=uio0 out=net2
        do 1 { rise: d1 }
        mov h, cut
        do 4 stream { fall: get }       # b as a falls gives bits 7, 5, 3, 1
        mov x, 0
        mov p, 0
        mov z, 0
byte:   mov z, io
        ld y, [z+ODD]
        pull z, 2
        bset z, 8, cut
        ld z, [z+ODD]
        shr z, 1
        or y, z
        xor x, y
        bne p, 0, known
        shl p, y, 2
        add p, 5                # bytes in all
known:  dec p, keep
        mov y, 0x100
        beq x, 0, stop
cut:    mov y, 0x200
stop:   idle
        pin net2, low           # ends other listener, which always says so
        jmp look
flush:  pull z, 2
look:   bclr z, 8, flush
        guard off
        mode
        mov p, 60
        wire ck=uio1
        do 1 { now: }
        do 1 { high: }          # sender let go
        push 1, y
        jmp start
keep:   push 1, y
        jmp byte

even:   guard off
        mode
        mov h, over
        mov q, GAP
        wire ck=net2
        do 1 { rise: }
        guard net2 low
        wire ck=uio0
        do 1 { fall: }          # b may fall before this
        mode limit
nib:    wire in=uio0 ck=uio1
        do 4 { fall: get }      # a as b falls gives bits 6, 4, 2, 0
        wire ck=uio0
        mov x, io
        push 2, x
        do 1 { fall: }
        jmp nib
over:   mov x, 0x100
        push 2, x
        jmp even

# whole packet has to follow at 4 us a byte
send:   pull x, 0
        pin net0, high
        pin net1, low
        mov y, 0
        shl q, x, 2
        add q, 4                # bytes before a checksum
        pin net1, high          # both waves start
        jmp say
more:   pull x, 0
say:    xor y, x
        push 3, x
        push 4, x
        dec q, more
        push 3, y
        push 4, y
        mov x, 0x100
        push 3, x
        push 4, x
        pull z, 5
        pull z, 5
        pin net0, low
        jmp send

wavea:  wire ck=net1 out=uio0
        mov p, STEP
        mov q, 60
mora:   do 1 { rise: ; q: }
        mov io, 0x800
        do 12 stream { p: put }
        mov io, 0x01f           # start
nexta:  pull x, 3
        bset x, 8, enda
        shr z, x, 4
        ld z, [z+OF_A]
        mov io, z
        and z, x, 15
        ld z, [z+OF_A]
        mov io, z
        jmp nexta
enda:   mov io, 0xe67
        sync
        do 1 { p: dz }
        push 5, zero
        jmp mora

waveb:  wire ck=net1 out=uio1
        mov p, STEP
        mov q, 60
morb:   do 1 { rise: ; q: }
        mov io, 0xe66
        do 12 stream { p: put }
        mov io, 0x67f           # start
nextb:  pull x, 4
        bset x, 8, endb
        shr z, x, 4
        ld z, [z+OF_B]
        mov io, z
        and z, x, 15
        ld z, [z+OF_B]
        mov io, z
        jmp nextb
endb:   mov io, 0xc03
        sync
        do 1 { p: dz }
        push 5, zero
        jmp morb

reply:  mov z, 0
take:   pull x, 1
        bge x, 0x100, whole
        bge z, 4, take          # a header is enough
        st x, [my+z]
        add z, 1
        jmp take
whole:  bne x, 0x100, reply
        ld x, [my+2]
        and x, 0x3f             # upper bits say which port this is
        bne x, 0x20, reply
        ld x, [my+3]
        mov z, ROWS-3
row:    add z, 3
        ld y, [z]
        beq y, 0x100, found     # not a command for this device
        sub y, x
        bne y, 0, row
found:  mov p, REST
        do 1 { now: ; p: }
        ld p, [z+1]
        ld z, [z+2]
        ld y, [z]
        push 0, y
        ld x, [my+2]
        push 0, x
        ld x, [my+1]
        push 0, x
        push 0, p
        shl y, 1
        beq y, 0, reply
data:   add z, 1
        ld x, [z]
        and p, x, 0xff
        push 0, p
        shr x, 8
        push 0, x
        dec y, data
        jmp reply
