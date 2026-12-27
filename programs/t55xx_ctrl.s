# t5577 programmer, makes a 125 kHz field on uo0 and stops this field for each bit
# queue 0 takes how many bits a command has, then those bits, high ones first
# 38 bits write a block, 1 0 0, then 32 bits of data and 3 of a block number
# no bits at all are one gap alone, so a tag goes back to sending all its blocks
.equ CYCLE 480          # clocks in a cycle of this field
.equ ZERO 24            # cycles of field for a 0
.equ ONE 56
.equ START 30           # cycles in a first gap
.equ GAP 20             # and in others
.equ REST 800           # cycles until a tag has stored a block

        pin net0, low
        spawn field
        wire out=net0
        mov p, CYCLE
        do 1 { p: d1 }
loop:   pull y, 0
        mov q, START*CYCLE
        do 1 { now: d0 ; q: d1 }
        mov q, GAP*CYCLE
        beq y, 0, done
next:   pull x, 0
        mov z, 16
bit:    mov p, ZERO*CYCLE
        bclr x, 15, send
        mov p, ONE*CYCLE
send:   do 1 { p: d0 ; q: d1 }
        shl x, 1
        dec y, more
done:   mov x, REST/100
        mov p, 100*CYCLE
rest:   do 1 { p: }
        dec x, rest
        jmp loop
more:   dec z, bit
        jmp next

field:  wire ck=net0 out=uo0    # a square wave while net0 is high
        mov p, CYCLE/2
        mov q, CYCLE/2
        mov h, off
off:    guard off
        do 1 { now: d0 }
        do 1 { rise: d1 }
        guard net0 low
        do 1 stream { p: d0 ; q: d1 }
        sync
