# finds devices which say nothing until somebody talks to them, on uio0 to uio7 in any order
# one thread drives an order of wires while copies listen on every other wire at once
# queue 0 takes 1, plus wires to leave alone in bits 15 to 8
# queue 1 gives four words for each device, a kind, wires of 4 bits each, then an id, and 0 after a last order
# 1 jtag, tck tms tdo tdi, 15 for no tdi, and its idcode, low half first
# 2 swd, clock and data, and its idcode
.equ HALF 30            # 1 MHz
.equ READY 240          # clocks until every copy listens
.equ WATCH 4096         # looks before we drive anything, 0.8 ms

.equ SKIP 0             # shared words, wires to leave alone
.equ LOOP 1             # where a next order starts
.equ ORDER 2
.equ USED 4             # all wires no copy should hear
.equ PINS 5
.equ ID 6
.equ TDO 8
.equ TDI 9              # 16 until an id came twice, then 15 until tdi is known
.equ TRY 10
.equ PART 12            # what to do with two wires

start:  pull x, 0
        mov y, pins
        mov z, y
        mov q, WATCH
look:   mov p, pins
        or y, p
        and z, p
        dec q, look
        xor y, z                # somebody else moves these wires
        and y, 255
        shr z, x, 8
        or y, z
        st y, [SKIP]
        mov y, debug
        st y, [PART]
        mov y, pair
        mov x, 63
        st y, [LOOP]
        st x, [ORDER]
        jr y

next:   ld x, [ORDER]
        beq x, 0, done
        sub x, 1
        st x, [ORDER]
        ld y, [LOOP]
        jr y
done:   push 1, zero
        jmp start

# data in bits 2 to 0 of this order and clock above
pair:   shr y, x, 3
        and x, 7
        xor z, x, y
        beq z, 0, next
        mov p, 1
        shl p, x
        mov q, 1
        shl q, y
        or p, q
        ld q, [SKIP]
        and z, p, q
        bne z, 0, next
        or p, q
        st p, [USED]
        shl y, 5
        or y, x
        shl x, 10
        or y, x
        st y, [PINS]
        mov pins, y
        ld y, [PART]
        jr y

# gives kind x and extra wires y, then an id
tell:   push 1, x
        ld x, [PINS]
        shr z, x, 5
        and z, 7
        or y, z
        and x, 7
        shl x, 4
        or y, x
        push 1, y
        ld x, [ID]
        push 1, x
        ld x, [ID+1]
        push 1, x
        jr q

debug:  mode lsb
        mov p, HALF
        mov q, READY
        do 1 { now: d1 c1 }
        spawn hear              # knows our last event, so its clocks are ours
        do 1 { q: }
        mov io, 0x2fff          # tms for a reset, then on to an id
        do 16 { p: put c0 ; p: c1 }
        do 16 { p: d0 c0 ; p: c1 }
        do 16 { p: d0 c0 ; p: c1 }
        pull x, 2               # wire of tdo plus 1, or 0
        beq x, 0, swd

        sub x, 1
        st x, [TDO]
        mov y, 1
        shl y, x
        ld z, [USED]
        or z, y
        st z, [USED]
        mov y, 16
        st y, [TDI]
        mov x, 7
tdi:    st x, [TRY]             # sends 16 bits into this wire and looks for them behind an id
        ld y, [USED]
        shr y, y, x
        bset y, 0, other
        ld pins, [PINS]
        mov io, 0x2fff
        do 16 now { p: put c0 ; p: c1 }
        ld y, [PINS]
        and y, 0x3e0
        ld z, [TDO]
        or y, z
        shl z, x, 10
        sync
        or pins, y, z           # tms stays low
        mov io, 0x5a3c
        do 16 { p: put c0 ; p: c1 get }
        mov y, io
        do 16 { p: c0 ; p: c1 get }
        mov z, io
        do 16 { p: c0 ; p: c1 get }
        ld q, [ID]
        xor y, q
        ld q, [ID+1]
        xor z, q
        or y, z
        mov z, io
        do 1 { now: dz }
        bne y, 0, other         # another id, as with a reset wire
        mov y, 15
        st y, [TDI]
        xor z, 0x5a3c
        bne z, 0, other
        st x, [TDI]
        jmp jtag
other:  sub x, 1
        blt x, 8, tdi
jtag:   ld x, [TDI]
        bset x, 4, swd
        shl y, x, 12
        ld x, [TDO]
        shl x, 8
        or y, x
        mov x, 1
        jal q, tell

swd:    sync
        ld pins, [PINS]
        do 1 { now: d1 }
        jal z, ones
        mov io, 0xe79e          # leaves jtag for swd
        do 16 { p: put c0 ; p: c1 }
        jal z, ones
        mov io, 0xa500          # 8 zeros, then a request for an id
        do 16 { p: put c0 ; p: c1 }
        do 1 { p: dz c0 ; p: c1 }
        do 3 { p: c0 ; p: c1 get }
        mov x, io
        bne x, 1, quiet
        do 16 { p: c0 ; p: c1 get }
        mov x, io
        st x, [ID]
        do 16 { p: c0 ; p: c1 get }
        mov y, io
        st y, [ID+1]
        do 1 { p: c0 ; p: c1 get }
        xor x, y
        par x, x, 0xffff
        xor x, x, io
        bne x, 0, quiet
        mov y, 0
        mov x, 2
        jal q, tell
quiet:  do 1 { now: dz cz }
        jmp next
ones:   mov y, 4
more:   do 14 { p: d1 c0 ; p: c1 }
        dec y, more
        jr z

# copies hear 32 bits after 16 clocks, and an id begins with a one
hear:   mov h, deaf
        fork 8
        ld y, [USED]
        shr y, y, x
        claim y clear 0
        mov pins, x
        do 1 { q: }
        do 16 { p: ; p: }
        do 16 { p: ; p: get }
        mov y, io
        do 16 { p: ; p: get }
        claim y set 0
        and z, y, 254
        claim z != 254          # no maker has 127, and a quiet wire reads ones
        mov z, io
heard:  cut
        st y, [ID]
        st z, [ID+1]
        add x, 1
        push 2, x
        halt
deaf:   push 2, zero
        halt
