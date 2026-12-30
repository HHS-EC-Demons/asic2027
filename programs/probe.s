# finds devices which say nothing until somebody talks to them, on uio0 to uio7 in any order
# one thread drives an order of wires while copies listen on every other wire at once
# queue 0 takes 1 for debug ports, 2 for a spi flash or 3 for i2c, plus wires to leave alone in bits 15 to 8
# queue 1 gives four words for each device, a kind, wires of 4 bits each, then an id, and 0 after a last order
# 1 jtag, tck tms tdo tdi, 15 for no tdi, and its idcode, low half first, again for each chip of a chain
#   from tdo on, with an id of 0 for a chip without one
# 2 swd, clock and data, and its idcode
# 3 spi flash, clock select mosi miso, then type and size, then maker
# 4 i2c, clock and data, then an address
.equ HALF 30            # 1 MHz for debug ports and flash
.equ STEP 50            # 400 kHz for i2c, where a bit takes three steps
.equ READY 240          # clocks until every copy listens
.equ WATCH 4096         # looks before we drive anything, 0.8 ms

.equ SKIP 0             # shared words, wires to leave alone
.equ LOOP 1             # where a next order starts
.equ ORDER 2
.equ PAIR 3             # two wires we drive, a bit for each
.equ USED 4             # all wires no copy should hear
.equ PINS 5
.equ ID 6
.equ TDO 8
.equ TDI 9              # 16 until an id came twice, then 15 until tdi is known
.equ TRY 10
.equ OLD 11             # a last answer, since an answer has to come twice
.equ PART 12            # what to do with two wires
.equ MORE 13            # where a list of further ids ends
.equ IDS 16             # this list, two words for each chip
.equ MARK 0x5aff        # no maker has 127, so no id begins like this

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
        and x, 3
        mov y, debug
        beq x, 1, two
        mov y, i2c
        beq x, 3, two
        mov y, flash
        mov x, 511              # three wires, 3 bits each
        jmp begin
two:    st y, [PART]
        mov y, pair
        mov x, 63
begin:  st y, [LOOP]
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
        st p, [PAIR]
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
        mov y, IDS
        st y, [MORE]
        mov x, 7
tdi:    do 1 { high: }          # tck stays high for HALF or longer
        ld y, [USED]            # sends a mark into this wire and looks for it behind all ids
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
        mov io, MARK
        do 16 { p: put c0 ; p: c1 get }
        mov y, io
        do 16 { p: c0 ; p: c1 get }
        mov z, io
        ld q, [ID]
        xor y, q
        ld q, [ID+1]
        xor z, q
        or y, z
        bne y, 0, drop          # another id, as with a reset wire
        mov y, 15
        st y, [TDI]
        mov z, IDS
chain:  do 1 { high: }
        do 1 now { p: c0 ; p: c1 get }
        mov y, io
        mov q, 0
        beq y, 0, chip          # a chip without an id has one zero here
        do 1 { high: }
        do 15 now { p: c0 ; p: c1 get }
        shl y, io, 1
        or y, 1
        and q, y, 254
        beq q, 254, end         # our mark, or ones of a quiet wire
        do 1 { high: }
        do 16 now { p: c0 ; p: c1 get }
        mov q, io
chip:   st y, [z]
        st q, [z+1]
        add z, 2
        blt z, IDS+14, chain
        jmp drop
end:    st z, [MORE]
        xor y, MARK
        bne y, 0, drop
        st x, [TDI]
        mov x, 0                # no other wire has to try
drop:   do 1 { now: dz }
other:  sub x, 1
        blt x, 8, tdi
        ld x, [TDI]
        bset x, 4, swd          # no id came twice
        mov z, IDS
each:   st z, [TRY]
        shl y, x, 12
        ld x, [TDO]
        shl x, 8
        or y, x
        mov x, 1
        jal q, tell
        ld z, [TRY]
        ld x, [MORE]
        xor x, z
        beq x, 0, swd
        ld x, [z]
        st x, [ID]
        ld x, [z+1]
        st x, [ID+1]
        add z, 2
        ld x, [TDI]
        jmp each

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

# clock in bits 2 to 0, select in bits 5 to 3 and mosi above
flash:  mode
        and y, x, 7
        shr z, x, 3
        and z, 7
        shr x, 6
        st z, [TRY]
        mov p, 1
        shl p, y
        mov q, 1
        shl q, z
        mov z, 1
        shl z, x
        add p, q
        add p, z                # a wire used twice carries into another bit
        or q, z
        mov z, 1
        shl z, y
        or q, z
        xor p, q
        bne p, 0, next
        ld p, [SKIP]
        and z, p, q
        bne z, 0, next
        or p, q
        st p, [USED]
        shl y, 5
        shl x, 10
        or y, x
        st y, [PINS]
        st zero, [OLD]
read:   ld x, [TRY]
        shl x, 10
        ld y, [PINS]
        and y, 0x3e0
        or pins, y, x
        mov p, HALF
        mov q, READY
        do 1 { now: d1 c0 ; p: d0 }     # selects
        sync
        ld pins, [PINS]
        spawn hears
        do 1 { q: }
        mov io, 0x9f
        do 8 { p: put c0 ; p: c1 }
        do 8 { p: d0 c0 ; p: c1 }
        do 16 { p: d0 c0 ; p: c1 }
        do 1 { p: dz c0 }
        pull x, 2
        st x, [TDO]
        ld x, [TRY]
        shl x, 10
        ld y, [PINS]
        and y, 0x3e0
        sync
        or pins, y, x
        do 1 { now: d1 ; p: dz cz }
        ld x, [TDO]
        beq x, 0, next
        ld y, [ID+1]
        shl y, 8
        ld z, [ID]
        xor y, z
        ld z, [OLD]
        st y, [OLD]
        xor y, z
        bne y, 0, read
        sub x, 1
        shl y, x, 12
        ld x, [PINS]
        shr x, 10
        shl x, 8
        or y, x
        ld x, [TRY]
        shl x, 4
        or y, x
        sync
        ld x, [PINS]
        and x, 0x3e0
        st x, [PINS]
        mov x, 3
        jal q, tell
        jmp next

hears:  mov h, deaf
        fork 8
        ld y, [USED]
        shr y, y, x
        claim y clear 0
        mov pins, x
        do 1 { q: }
        do 8 { p: ; p: }
        do 8 { p: ; p: get }
        mov z, io
        do 16 { p: ; p: get }
        par y, z, 255
        claim y != 0            # a maker has an odd count of ones
        mov y, io
        claim y != 0
        add y, 1
        claim y != 0
        sub y, 1
        jmp heard

i2c:    mode od
        and x, pins, 255
        ld y, [PAIR]
        and x, y
        xor x, y
        bne x, 0, next          # a bus rests high
        st x, [OLD]
        st x, [ID+1]
        mov p, STEP
        do 1 { now: dz cz }
        mov x, 8
address:
        shl y, x, 1             # a write of nothing
        rev y, y, 8
        do 1 { now: ; p: d0 }   # start
        do 1 { p: c0 }
        mov z, 8
bit:    mov io, y
        do 1 { p: put ; p: cz }
        do 1 { p: c0 }
        shr y, 1
        dec z, bit
        do 1 { p: dz ; p: cz }
        do 1 { p: get c0 }
        do 1 { p: d0 ; p: cz }
        do 1 { p: dz }          # stop
        mov y, io
        bset y, 0, silent
        ld z, [OLD]
        st x, [OLD]
        xor z, x
        bne z, 0, address
        st x, [ID]
        mov y, 0
        mov x, 4
        jal q, tell
        ld x, [ID]
silent: add x, 1
        blt x, 120, address
        jmp next
