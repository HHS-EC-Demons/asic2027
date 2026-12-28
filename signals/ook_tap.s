# manchester listener at 1024 bit/s on uio0, behind a 433 MHz receiver, drives nothing
# queue 1 gives bits of a message in words of 8, first one highest and high before low is a 1
# then 0x1000 plus 0x100 for each bit after a last whole word, plus these bits
.equ BIT 58594

        wire in=uio0 ck=uio0
idle:   mode
        mov h, idle
        do 1 { rise: }
        mode limit
        mov q, 65535            # 1.1 bits
        do 1 { fall: }          # middle of a 1, whatever comes first
        mov p, BIT*3/4
        mov q, BIT/2
        mov h, over
word:   mov x, 0
        mov z, 8
bit:    do 1 { p: ; edge: get } # skips an edge between bits
more:   shl x, 1
        or x, io
        dec z, bit
        push 1, x
        jmp word
over:   mov y, 8
        sub y, z
        shl y, 8
        or y, x
        add y, 0x1000
        push 1, y
        mov h, idle
        mov q, BIT
        do 1 { edge: get }      # a middle, if edges between bits of a preamble came before
        mov q, BIT/2
        mov h, over
        mov x, 0
        mov z, 8
        jmp more
