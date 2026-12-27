# pdi port of an xmega chip, pdi_clk ui0, pdi_data uio0 with a pull up
# holds 256 bytes at data words 256 to 511, which repeat over all addresses
# takes all pdi instructions, shows nvmen in status once a right key came, and keeps a guard time set in ctrl
.equ LIMIT 6000         # 100 us, a clock which stays away for so long turns this port off
.equ STATUS 0
.equ CTRL 2
.equ PTR 3              # 4 bytes, low one first
.equ ARG 8              # 4 bytes, an address or a count
.equ OP 13
.equ COUNT 14           # bytes in one group
.equ REP 15             # groups
.equ BASE 16            # where an address is held
.equ OFF 17             # added to its low byte
.equ BYTE 18
.equ TALK 19            # 1 while this port sends
.equ KEY 20
.equ IMG 256
.word STATUS 0 0 0
.word PTR 0 0 0 0 0
.word ARG 0 0 0 0 0
.word KEY 0xff 0x88 0xd8 0xcd 0x45 0xab 0x89 0x12

        mode lsb
        wire in=uio0 ck=ui0 out=uio0
        spawn ear
quiet:  guard off
        do 1 { now: dz }
        mov x, 1
        st x, [REP]
        mov h, quiet
        guard net0 high         # port is off
next:   mov x, 0
        st x, [TALK]
        jal q, byte
        st x, [OP]
        and y, x, 3
        add y, 1
        st y, [COUNT]
        bset x, 7, other
        bset x, 5, group
        jal p, number           # lds and sts bring an address
        mov x, ARG
        st x, [BASE]
        mov x, IMG
        st x, [OFF]
        jmp all

# ld and st use *(ptr), *(ptr++) or ptr
group:  ld x, [OP]
        mov y, PTR
        mov z, IMG
        bset x, 2, based
        ld y, [PTR]
        bclr x, 3, copy
        mov y, PTR
        mov z, 0
copy:   st y, [ARG]
        mov y, ARG
based:  st y, [BASE]
        st z, [OFF]
all:    ld y, [COUNT]
each:   ld x, [OP]
        bset x, 6, put
        jal p, spot
        ld x, [z]
        jal q, give
        jmp on
put:    jal q, byte
        st x, [BYTE]
        jal p, spot
        ld x, [BYTE]
        st x, [z]
on:     dec y, each
        ld x, [REP]
        sub x, 1
        st x, [REP]
        bne x, 0, group
        mov x, 1
        st x, [REP]
        jmp next

# leaves a memory word in z and moves its address on
spot:   ld z, [BASE]
        ld q, [z]
        ld x, [OFF]
        add q, x
carry:  ld x, [z]
        add x, 1
        and x, 0xff
        st x, [z]
        add z, 1
        beq x, 0, carry
        mov z, q
        jr p

other:  bset x, 5, some
        and z, x, 3
        bset x, 6, stcs
        ld x, [z]               # ldcs
        bne z, 1, whole
        and x, 1                # shows if a chip is held in reset
whole:  jal q, give
        jmp next
stcs:   jal q, byte
        bne z, STATUS, keep
        bclr x, 1, next
        mov x, 0                # ends nvmen
keep:   st x, [z]
        jmp next
some:   bset x, 6, key
        mov x, 0                # repeat
        st x, [ARG+1]
        jal p, few
        ld x, [ARG+1]
        shl x, 8
        ld z, [ARG]
        or x, z
        add x, 1
        st x, [REP]
        jmp next
key:    mov y, 0
        mov z, 0
same:   jal q, byte
        ld p, [z+KEY]
        xor x, p
        or y, x
        add z, 1
        bne z, 8, same
        bne y, 0, next
        mov x, 2
        st x, [STATUS]
        jmp next

# gets an address, or y bytes, into arg
number: shr y, x, 2
        and y, 3
        add y, 1
few:    mov z, ARG
more:   jal q, byte
        st x, [z]
        add z, 1
        dec y, more
        jr p

# sends x, after a guard time if a host sent last
give:   st x, [BYTE]
        ld x, [TALK]
        bne x, 0, say
        mov x, 1
        st x, [TALK]
        ld x, [CTRL]
        mov z, 64
        shr z, x
        add z, 2
hush:   do 2 { fall: }
        dec z, hush
say:    ld x, [BYTE]
        par z, x, 0xff
        shl x, 1
        shl z, 9
        or x, z
        or x, 0xc00             # start 0, byte, even parity, 2 stops
        mov io, x
        do 12 { fall: put }
        do 1 { fall: dz }
        pull x, 2               # own frame comes back, unless a host sends too
        blt x, 0x200, back
        bset x, 9, next
lost:   pull x, 2               # an error ends all until a break
        bclr x, 9, lost
        jmp next

# next byte in x
byte:   pull x, 2
        bset x, 9, next
        bset x, 10, lost
        and x, 0xff
back:   jr q

# puts each frame in queue 2, or 0x200 for a break and 0x400 for an error
ear:    wire in=uio0 ck=ui0 out=net0
        mov q, LIMIT
off:    mov h, off
        mode lsb
        do 1 { now: d1 }
        mov x, 0
        st x, [STATUS]
        st x, [STATUS+1]
        st x, [CTRL]
        mov x, 0x200
        push 2, x
        do 1 { rise: is1 }      # 16 clocks with data high turn this port on
        mode lsb limit
        do 14 { rise: is1 }
        do 1 { rise: is1 d0 }
        mov h, start
        jmp ones
start:  bset pins, 0, off       # no clock
        do 9 { rise: get }      # byte, parity
        mov x, io
        par y, x, 0x1ff
        do 1 { rise: get }      # stop
        bclr io, 0, bad
        bne y, 0, bad
        push 2, x
        jmp ones
bad:    mov h, off
        beq x, 0, cut           # low for 11 bits
        mov x, 0x400
        push 2, x
again:  mov y, 12
low:    do 1 { rise: get }
        bset io, 0, again
        dec y, low
cut:    mov x, 0x200
        push 2, x
held:   do 1 { rise: get }
        bclr io, 0, held
        mov h, start
ones:   do 16 { rise: is1 }
        jmp ones
