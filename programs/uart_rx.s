# uart receiver, bytes from ui0 to queue 1
.equ BIT 521

        wire in=ui0 ck=ui0
        mode lsb
        mov p, BIT
        mov q, BIT/2
        mov h, loop             # a bad stop bit drops that byte
loop:   do 1 { fall: ; q: is0 }
        do 8 { p: get }
        do 1 { p: is1 }
        push 1, io
        jmp loop
