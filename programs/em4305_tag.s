# em4305 tag, ui0 is a square wave from its coil which stops for each 0 of a command
# uo0 low puts a load on this coil, manchester, a 1 is low then high
# data words 0 to 31 hold words 0 to 15, low half first, so 2 and 3 are its serial number
# 4 and 5 a password, 8 and 9 settings, and from 10 on what a tag sends when nobody talks
# reads, writes and logs in, but has no protect and disable commands
.equ GAP 1440           # clocks without an edge that make a gap, 3 cycles
.equ PAUSE 73           # cycles before an answer, 586 us
.equ STORE 1352         # cycles to store a word, 10.8 ms
.equ WORDS 0
.word WORDS 0x0032 0x0004 0x5678 0x1234 0 0 0 0
.equ SETUP 8            # 64 cycles a bit, manchester, words 5 and 6
.word SETUP 0x805f 0x0001 0 0 0 0 0 0
.equ LAST 0             # private words, end of what a tag sends
.equ AT 1
.equ COMMAND 2
.equ WRONG 3
.equ COLUMNS 4
.equ LEFT 5
.equ LOW 6
.equ HIGH 7
.equ OPEN 8             # 1 after a login

        wire ck=ui0 out=uo0
        mov q, GAP
        mov x, 0
        st x, [my+OPEN]
all:    mode limit
        mov h, stop
        do 1 { now: d1 }
        ld x, [SETUP]
        shr x, 14               # number of a last word
        ld y, [SETUP+1]
        shl y, 2
        and y, 12
        or x, y
        add x, 1
        shl x, 1
        st x, [my+LAST]
again:  mov z, 10
next:   st z, [my+AT]
        ld x, [z]
        mov z, 16
        jal y, tell
        ld z, [my+AT]
        add z, 1
        ld y, [my+LAST]
        sub y, z
        bne y, 0, next
        jmp again

stop:   do 1 { now: d1 }        # first gap
        mov z, 1
        jal y, hear
        bset x, 15, all         # a command starts with a 0
        mov z, 4
        jal y, hear
        shr x, 12
        par y, x, 15
        bne y, 0, all           # no answer to an unknown command
        st y, [my+WRONG]
        and x, 7
        st x, [my+COMMAND]
        beq x, 4, data
        bge x, 3, all
        beq x, 0, all
        mov z, 7                # word number, two zeros and a parity
        jal y, hear
        shr x, 9
        par y, x, 0x7f
        st y, [my+WRONG]
        and x, 15
        shl x, 1
        st x, [my+AT]
        ld x, [my+COMMAND]
        beq x, 1, read
data:   mov x, 0
        st x, [my+COLUMNS]
        mov x, 4
byte:   st x, [my+LEFT]
        mov z, 9
        jal y, hear
        shr x, 7
        par y, x, 0x1ff
        ld z, [my+WRONG]
        or y, z
        st y, [my+WRONG]
        and x, 0xff
        ld y, [my+COLUMNS]
        xor y, x
        st y, [my+COLUMNS]
        ld z, [my+LOW]          # both halves move down by a byte
        shr z, 8
        ld y, [my+HIGH]
        shl p, y, 8
        or z, p
        st z, [my+LOW]
        shr y, 8
        shl x, 8
        or y, x
        st y, [my+HIGH]
        ld x, [my+LEFT]
        dec x, byte
        mov z, 9                # parities of columns and a 0
        jal y, hear
        shr x, 7
        ld y, [my+COLUMNS]
        xor x, y
        ld y, [my+WRONG]
        or x, y
        bne x, 0, refuse
        ld x, [my+LOW]
        ld y, [my+HIGH]
        ld z, [my+COMMAND]
        beq z, 2, write
        ld z, [WORDS+4]         # log in
        xor x, z
        ld z, [WORDS+5]
        xor y, z
        or x, y
        bne x, 0, refuse
        mov x, 1
        st x, [my+OPEN]
        mov x, PAUSE
        jmp accept
write:  ld z, [my+OPEN]
        bne z, 0, free
        ld z, [SETUP+1]
        bset z, 4, refuse       # writes need a login
        ld z, [my+AT]
        beq z, 4, refuse        # a password always does
free:   ld z, [my+AT]
        beq z, 2, refuse
        bge z, 28, refuse
        st x, [z]
        st y, [z+1]
        mov x, STORE
accept: jal y, rest
        mov x, 0x50             # 0 0 0 0 1 0 1 0
        jmp reply
refuse: mov x, PAUSE
        jal y, rest
        mov x, 0x80             # 0 0 0 0 0 0 0 1
reply:  mov z, 8
        jal y, tell
        jmp all

read:   ld x, [my+WRONG]
        bne x, 0, refuse
        ld z, [my+AT]
        beq z, 4, refuse        # nobody reads a password
        blt z, 4, show
        ld x, [SETUP+1]
        bclr x, 2, show
        ld x, [my+OPEN]
        beq x, 0, refuse
show:   mov x, PAUSE
        jal y, rest
        mov x, 0x50
        mov z, 8
        jal y, tell
        mov x, 0
        st x, [my+COLUMNS]
half:   ld z, [my+AT]
        ld x, [z]
        ld y, [my+COLUMNS]
        xor y, x
        st y, [my+COLUMNS]
        jal y, row
        ld z, [my+AT]
        ld x, [z]
        shr x, 8
        jal y, row
        ld z, [my+AT]
        add z, 1
        st z, [my+AT]
        bset z, 0, half
        ld x, [my+COLUMNS]
        shr y, x, 8
        xor x, y
        and x, 0xff
        mov z, 9
        jal y, tell
        jmp all

rest:   mode                    # x cycles once field is back
        do 1 { rise: }
        mode limit
        mov h, stop
idle:   do 1 { rise: }
        dec x, idle
        jr y

hear:   mov h, off              # z bits, low one first, at top of x
        mode
        do 1 { rise: }          # field may still be off
        mode limit
        mov p, 31
on:     do 1 { rise: }
        dec p, on
        shr x, 1
        or x, 0x8000            # no gap in 32 cycles
        jmp then
off:    shr x, 1                # field stopped
then:   dec z, hear
        jr y

row:    and x, 0xff             # 8 bits and their parity
        par z, x, 0xff
        shl z, 8
        or x, z
        mov z, 9
tell:   mov io, x               # z bits of x, low one first
        ld p, [SETUP]
        and p, 0x3f             # cycles in half a bit, less one
        do 1 { rise: putn }
one:    do 1 { rise: }
        dec p, one
        mov io, x
        ld p, [SETUP]
        and p, 0x3f
        do 1 { rise: put }
two:    do 1 { rise: }
        dec p, two
        shr x, 1
        dec z, tell
        jr y
