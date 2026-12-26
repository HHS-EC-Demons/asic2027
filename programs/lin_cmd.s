# lin 2.x commander, txd uo0, rxd ui0
# queue 0 word is an id, plus 0x100 times 1 to 8 data bytes, 0x1000 for a classic checksum,
# and 0x2000 to send data itself from next words
# queue 1 gives bytes heard, then 0x100 good, 0x200 bad checksum, 0x400 no answer, 0x800 clash
.equ BIT 3125

        wire in=ui0 ck=ui0 out=uo0
        mode lsb
        mov p, BIT/2
        do 1 { now: d1 }
loop:   pull x, 0
        st x, [my]
        mov h, clash
        do 1 { now: d0 }
        do 13 { p: ; p: is0 }
        do 1 { p: ; p: d1 }     # break of 14 bits
        do 2 { p: }
        mov x, 0x55
        jal q, say
        ld x, [my]
        and x, 0x3f
        par y, x, 0x17          # two parity bits guard an id
        shl y, 6
        or y, x
        par z, x, 0x3a
        xor z, 1
        shl z, 7
        or y, z
        mov x, y
        jal q, say
        ld x, [my]
        bclr x, 12, sum
        mov y, 0                # classic checksum leaves out id
sum:    shr z, x, 8
        and z, 15
        bclr x, 13, listen
send:   pull x, 0
        add y, x
        jal q, say
        dec z, send
        jal q, fold
        jal q, say
        mov x, 0x100
        jmp tell
listen: mov h, none
        jal q, hear
        push 1, x
        add y, x
        dec z, listen
        jal q, hear
        add y, x
        jal q, fold
        mov y, x                # zero when sum and checksum agree
        mov x, 0x100
        beq y, 0, tell
        mov x, 0x200
tell:   guard off
        push 1, x
        do 2 { p: }
        jmp loop
none:   idle
        mov x, 0x400
        jmp tell
clash:  do 1 { now: d1 }
        mov x, 0x800
        jmp tell

say:    shl x, 1                # start bit, byte x, stop bit, each checked on its way back
        or x, 0x200
        mov io, x
        do 10 { p: put ; p: isout }
        jr q

hear:   mov h, begin
        guard ui0 low
        do 16 now { p: ; p: }
        jmp none                # 16 quiet bits
begin:  guard off
        mov h, none
        do 1 { p: is0 }
        do 8 { p: ; p: get }
        do 1 { p: ; p: is1 }
        mov x, io
        jr q

fold:   shr x, y, 8             # sum with carries added back, then inverted
        and y, 0xff
        add y, x
        shr x, y, 8
        add x, y
        and x, 0xff
        xor x, 0xff
        jr q
