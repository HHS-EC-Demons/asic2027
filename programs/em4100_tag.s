# em4100 tag, field clock on ui0, uo0 switches a load on its coil
# data words 0 to 2 hold ten digits of its number, two in low half of word 0, then four and four
.equ HALF 32            # field cycles in half a bit, 32, 16 or 8
.equ ID 0
.word ID 0x01 0x2345 0x6789

        wire ck=ui0 out=uo0
        do 1 { now: d0 }
frame:  mov x, 0xffff           # nine ones start a frame
        mov z, 9
        jal q, send
        mov p, 0                # parity of columns
        mov y, 2                # place of a digit, counted in four words of four
digit:  st y, [my+0]
        shr z, y, 2
        ld x, [z+ID]
        shl y, 2
        shl x, y                # shifts wrap at 16
        shr x, 12
        xor p, x
        par y, x, 15
        shl x, 1
        or x, y
        shl x, 11
        mov z, 5
        jal q, send
        ld y, [my+0]
        add y, 1
        bne y, 12, digit
        shl x, p, 12
        mov z, 5                # columns and a 0
        jal q, send
        jmp frame

send:   shr io, x, 15           # z bits from top of x, a 1 is low then high
        mov y, HALF-1
        do 1 { rise: putn }
first:  do 1 { rise: }
        dec y, first
        shr io, x, 15
        mov y, HALF-1
        do 1 { rise: put }
second: do 1 { rise: }
        dec y, second
        shl x, 1
        dec z, send
        jr q
