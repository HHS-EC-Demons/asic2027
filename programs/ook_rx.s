# receiver for weather sensors of oregon scientific v3 on ui0, behind a 433 MHz receiver
# manchester with 1024 bits a second, a 1 is on then off, on times may be a third shorter than off times
# data word 0 holds how many digits a message has before its checksum, 15 with temperature and humidity
# queue 1 gives digits one by one, id first, then 0x100
# or 0x200 if a checksum is wrong or a message stops
.equ BIT 58594
.equ DIGITS 0
.word DIGITS 15

        wire in=ui0 ck=ui0
        mode limit lsb
hunt:   mov h, long
        mov q, BIT*3/4
        mov z, 0
short:  do 1 { edge: }          # two for each 1 of a start
        add z, 1
        jmp short
long:   blt z, 24, hunt
        do 1 { now: get }
        mov x, io
        bne x, 0, hunt
        mov h, hunt
        mov p, BIT*3/4
        mov q, BIT/2
        do 1 { rise: }          # half way in a 0, first bit of a sync
        do 3 { p: ; edge: get } # skip an edge between bits, get takes level before half way
        mov x, io
        bne x, 5, hunt          # 1 0 1
        mov h, broken
        mov y, 0
        ld z, [DIGITS]
digit:  do 4 { p: ; edge: get }
        mov x, io
        push 1, x
        add y, x
        dec z, digit
        do 8 { p: ; edge: get }
        mov x, io
        xor x, y
        bne x, 0, broken
        mov x, 0x100
        jmp tell
broken: mov x, 0x200
tell:   push 1, x
        jmp hunt
