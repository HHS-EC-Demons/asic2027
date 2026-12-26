# mil-std-1553b, tx+ uo0, tx- uo1, rx+ ui0, rx- ui1, both wires of a pair stay low in silence
#   terminal answers commands to station ADDR, queue 1 gives each command it served
#   control  queue 0 takes command words, queue 2 gives 0 and a status, or 1 if no good answer came
# words 0 to 31 go out, words 32 to 63 come in, whatever a subaddress says
.equ OUT 0
.equ IN 32
.equ ADDR 64            # station number of a terminal
.equ FLAGS 65           # low bits of its next status
.equ ERROR 0x400
.equ ALL 0x10           # last command went to all stations
.word ADDR 5 0

# page holds words left, index, return address, command, handler
terminal: jal y, begin
listen: mov z, listen
        mov q, 0
        jal y, first
        st x, [my+3]
        ld y, [ADDR]
        shr z, x, 11
        beq z, 31, ours
        xor z, y
        bne z, 0, listen
ours:   jal y, size
        ld y, [my+3]
        bset y, 10, fresh
        ld z, [my]
        beq z, 0, fresh
        mov h, spoilt
take:   jal y, next
        st zero, [FLAGS]
        ld z, [my+1]
        st x, [z+IN]
        add z, 1
        st z, [my+1]
        ld z, [my]
        sub z, 1
        st z, [my]
        bne z, 0, take
        jmp answer
fresh:  beq x, 0, answer        # this mode code reads an old status
        st zero, [FLAGS]
answer: mov h, spoilt
        wire in=ui1 ck=ui0
        mov p, 110
        do 1 { p: get is0 }     # nothing may follow a last word
        ld x, [my+3]
        shr z, x, 11
        beq z, 31, everyone
        shl x, z, 11
        ld y, [FLAGS]
        or x, y
        mov p, 280              # middle of sync 8 us after last bit
        mov z, 1
        jal y, send
        ld x, [my+3]
        bclr x, 10, served
        jal y, words
served: jal y, quiet
        ld x, [my+3]
        push 1, x
        jmp listen
everyone: bset x, 10, listen
        mov y, ALL
        st y, [FLAGS]
        push 1, x
        jmp listen
spoilt: mov y, ERROR
        st y, [FLAGS]
        jmp listen

control: jal y, begin
order:  pull x, 0
