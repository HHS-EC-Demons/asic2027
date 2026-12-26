# spi controller with LINES 4 or 2 data wires, cs uio0, sck uio3, data uio1 uio2 uio4 uio5
# queue 0 takes a command byte, then words to send plus 256 times words to read, then those words
# with 0x100 on a command its two words are a 24 bit address for one line, 16 bits then 8, and 4 clocks of rest
# reading starts 4 clocks after sending, and queue 1 gives words read
# each line thread sends every bit of a word at LINES times sck speed, one bit behind line below it,
# so at each rising sck all lines show their own bits
.equ LINES 4
.equ STEP 2             # clocks per bit on a line
.equ LEAD 50            # clocks from a start pulse to first bit
.equ EVEN 0x1111        # bits of a word that belong to uio1
.equ COUNT 0
.equ BUF 8              # room for 24 words per line

        pin uio0, high
        mov y, EVEN
        mov z, BUF
        mov p, LEAD
        wire in=uio1 ck=net0 out=uio1
        spawn line
        shl y, 1
        add z, 24
        add p, STEP
        wire in=uio2 ck=net0 out=uio2
        spawn line
        mov x, LINES
        beq x, 2, set
        shl y, 1
        add z, 24
        add p, STEP
        wire in=uio4 ck=net0 out=uio4
        spawn line
        shl y, 1
        add z, 24
        add p, STEP
        wire in=uio5 ck=net0 out=uio5
        spawn line
set:    wire ck=uio3 out=net0
        do 1 { now: d0 c0 }

main:   pull x, 0
        pull y, 0
        and q, y, 255
        mov z, BUF
        beq q, 0, cmd
fill:   pull p, 0
        st p, [z]
        add z, 1
        dec q, fill
cmd:    mov p, LINES*STEP/2
        wire ck=uio3 out=uio1
        pin uio0, low
        mov io, x
        do 8 now { p: put c0 ; p: c1 }
        bset x, 8, one
        and z, y, 255
        beq z, 0, back
        jal q, go
back:   shr z, y, 8
        beq z, 0, end
        or z, 256
        jal q, go
        mov p, 60               # last words are on their way to memory
        do 1 { now: c0 }
        do 1 { p: }
        pin uio0, high
        shr y, 8
        mov z, BUF
join:   ld x, [z]
        ld q, [z+24]
        or x, q
        mov q, LINES
        beq q, 2, two
        ld q, [z+48]
        or x, q
        ld q, [z+72]
        or x, q
two:    push 1, x
        add z, 1
        dec y, join
        jmp main
end:    do 1 { now: c0 }
        pin uio0, high
        jmp main
