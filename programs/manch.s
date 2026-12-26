# manchester and differential manchester at any rate, start any of these
#   send   plain, out uo0, a 1 rises inside its bit       hear   its receiver, in ui0
#   dsend  differential, out uo0, a 0 also flips at start  dhear  its receiver, in ui0
# queue 0 takes bytes with 0x100 on a last one, sent low bit first after a preamble
# queue 1 gives clocks per bit, plus 1 if plain wires are swapped, then bytes, then 0x100
# receivers find rate and polarity, plain ones with 16 copies and others with 8
.equ HALF 30            # half a bit in clocks for a sender, 6 or more
.equ LEAD 40            # clocks before a preamble
.equ FLIP 0             # 4 sends plain with wires swapped
.equ RATES 0
.equ OPEN 0x55
.equ SYNC 0xd5
.equ BASE 8+256+8192     # mode lsb limit tape
.word RATES 60 120 240 480 1200 2400 6000 12000      # clocks per bit, 25 percent either way

send:   mov mode, 8+FLIP        # low bit first
        wire out=uo0
        mov p, HALF
        do 1 { now: d0 }
first:  pull x, 0
        do 1 { now: }
        mov p, LEAD
        mov io, OPEN
        do 8 stream { p: putn ; p: put }
        mov p, HALF
        mov io, OPEN
        mov io, OPEN
        mov io, OPEN
        mov io, SYNC
more:   mov io, x
        bset x, 8, end
        pull x, 0
        jmp more
end:    do 1 { p: d0 }
        jal y, rest
        jmp first

dsend:  mode lsb nrzi
        wire out=uo0
        mov p, HALF
        do 1 { now: d0 }
first2: pull x, 0
        do 1 { now: }
        mov p, LEAD
        mov io, 0xff            # ones flip only inside a bit
        do 8 stream { p: put ; p: dflip }
        mov p, HALF
        mov io, 0xff
        mov io, 0xff
        mov io, 0x7f            # one 0 ends a preamble
more2:  mov io, x
        bset x, 8, end2
        pull x, 0
        jmp more2
end2:   jal y, rest
        jmp first2

rest:   mov x, 8                # quiet for eight bits
        do 1 { p: }
pause:  do 1 { p: }
        do 1 { p: }
        dec x, pause
        jr y

hear:   mark ui0                # tape time stands still while copies compute
        wire in=tape0 ck=tape0
        fork 16                 # 8 rates, straight and swapped
        and z, x, 7
        shr x, 3
        or x, BASE
        jal y, rate
lock:   mov h, hear
        jal y, touch
        do 8 { p: ; edge: get }
        mov y, io
        beq y, OPEN, seek
        claim y == 0xaa
seek:   do 1 { p: ; edge: get } # one more bit at a time until sync ends
        mov z, io
        shl z, 7
        shr y, 1
        or y, z
        beq y, SYNC, found
        beq y, OPEN, seek
        claim y == 0xaa
        jmp seek
found:  jal y, bytes
        jmp lock

dhear:  mark ui0
        wire in=tape0 ck=tape0
        fork 8
        mov z, x
        mov x, BASE+16          # nrzi
        jal y, rate
lock2:  mov h, dhear
        jal y, touch
        do 8 { p: ; edge: get } # levels before each inner edge, equal ones mean 0
        mov y, io
        and y, 0xfe             # nothing came before a first bit
        claim y == 0
seek2:  do 1 { p: ; edge: get }
        mov y, io
        beq y, 0, seek2
        jal y, bytes
        jmp lock2

rate:   ld q, [z+RATES]
        shr q, 1                # an edge must come within half a bit after p
        shr p, q, 1
        add p, q                # three quarters of a bit skips edges between bits
        jr y

touch:  sub z, x, 256           # no limit until a first edge
        mov mode, z
        do 1 { now: }
        do 1 { edge: }
        mov mode, x
        jr y

bytes:  cut
        do 8 stream { p: ; edge: get }
        mov h, over
        shl z, q, 1
        bset x, 0, tell         # straight ones invert a level heard before an edge
        bset x, 4, tell
        or z, 1
tell:   push 1, z
next:   mov z, io
        bclr x, 4, plain
        xor z, 0xff
plain:  push 1, z
        jmp next
over:   mov z, 0x100
        push 1, z
        jr y
