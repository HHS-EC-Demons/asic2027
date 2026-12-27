# digital caliper reader, clock ui0 rests high, data ui1
# queue 1 gives each reading, low 16 bits then 8 more
.equ QUIET 60000        # 1 ms without a clock starts a new reading

        wire in=ui1 ck=ui0
        mode lsb limit
        mov q, QUIET
        mov h, start
start:  do 16 { rise: get }
        mov x, io
        do 8 { rise: get }
        mov y, io
        push 1, x
        push 1, y
        jmp start
