# em4305 reader and writer, makes a 125 kHz field on uo0 and stops this field for each 0
# ui0 comes from its demodulator, manchester, a 1 is low then high
# queue 0 takes a command plus 16 times a word number, 1 reads a word, 2 writes one, 3 protects some, 4 logs in
# all but 1 take two words of data, low half first, and our chip adds each parity
# queue 1 gives a word that was read, low half first, then 0x100
# or 0x200 if a tag refused or a parity was wrong, or 0x300 if no answer came
.equ CYCLE 480          # clocks in a cycle of this field
.equ BIT 30720          # clocks in a bit of a tag, 64 cycles
.equ WAIT 60000         # 1 ms, an answer has 14 of these to start
.equ COMMAND 0          # private words
.equ COLUMNS 1
.equ WORD 2
.equ LEFT 3

        pin net0, low
        spawn field
        wire in=ui0 ck=ui0 out=net0
        mov p, CYCLE
        do 1 { p: d1 }
loop:   pull x, 0
        and y, x, 7
        st y, [my+COMMAND]
        par z, y, 7
        shl z, 3
        or y, z
        shl y, 1                # a 0 comes first, then a command and its parity
        shr z, x, 4
        par p, z, 15
        shl p, 6
        or z, p
        shl z, 5
        or x, y, z              # then a word number, two zeros and a parity
        mov q, 55*CYCLE
        do 1 { now: d0 ; q: d1 }
        mov z, 12
        ld y, [my+COMMAND]
        blt y, 3, first
        mov z, 5                # no word number
first:  jal y, send
        ld y, [my+COMMAND]
        beq y, 1, answer
        mov z, 0
        st z, [my+COLUMNS]
        mov z, 2
half:   st z, [my+LEFT]
        pull x, 0
        st x, [my+WORD]
        ld y, [my+COLUMNS]
        xor y, x
        st y, [my+COLUMNS]
        jal y, byte
        ld x, [my+WORD]
        shr x, 8
        jal y, byte
        ld z, [my+LEFT]
        dec z, half
        ld x, [my+COLUMNS]
        shr y, x, 8
        xor x, y
        and x, 0xff
        mov z, 9                # parities of columns and a 0
        jal y, send

answer: mode inv_in limit lsb
        mov h, silent
        mov q, WAIT
        mov z, 14
wait:   do 1 { fall: }          # half way in a first 0
        mov h, broken
        mov p, BIT*3/4
        mov q, BIT/2
        do 7 { p: ; edge: get } # 0 0 0 1 0 1 0 if all is well
        mov x, io
        bne x, 0x28, broken
        ld x, [my+COMMAND]
        bne x, 1, good
        mov y, 0                # parities of columns, and bit 9 set by a wrong row
        mov z, 4
row:    do 9 { p: ; edge: get }
        mov x, io
        par q, x, 0x1ff
        shl q, 9
        or y, q
        and x, 0xff
        xor y, x
        bset z, 0, high
        st x, [my+WORD]
        jmp more
high:   shl x, 8
        ld q, [my+WORD]
        or x, q
        push 1, x
more:   mov q, BIT/2
        dec z, row
        do 9 { p: ; edge: get }
        mov x, io
        xor x, y
        bne x, 0, broken
good:   mov x, 0x100
tell:   push 1, x
        mode
        jmp loop
broken: mov x, 0x200
        jmp tell
silent: dec z, wait
        mov x, 0x300
        jmp tell

byte:   and x, 0xff             # 8 bits and their parity
        par p, x, 0xff
        shl p, 8
        or x, p
        mov z, 9
send:   mov p, 18*CYCLE         # z bits of x, low one first
        mov q, 14*CYCLE
        bset x, 0, one
        do 1 { p: d0 ; q: d1 }
        jmp sent
one:    do 1 { p: ; q: }
sent:   shr x, 1
        dec z, send
        jr y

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
