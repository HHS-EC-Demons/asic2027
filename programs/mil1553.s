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
        do 1 { now: }
        st x, [my+3]
        jal y, size
        ld x, [my+3]
        mov p, 300              # at least 4 us since last message
        mov z, 1
        jal y, send
        ld x, [my+3]
        bset x, 10, sent
        jal y, words
sent:   jal y, quiet
        ld x, [my+3]
        shr z, x, 11
        jal y, size
        mov x, 0
        beq z, 31, done         # nobody answers a call to all
        mov z, silent
        mov q, 850              # 14 us and some more
        jal y, first
        st x, [my+5]
        ld y, [my+3]
        xor y, x
        shr y, 11
        bne y, 0, silent
        ld y, [my+3]
        bclr y, 10, done
        bset x, 10, done        # it heard an error and sends no words
        ld z, [my]
        beq z, 0, done
gather: jal y, next
        ld z, [my+1]
        st x, [z+IN]
        add z, 1
        st z, [my+1]
        ld z, [my]
        sub z, 1
        st z, [my]
        bne z, 0, gather
        ld x, [my+5]
done:   push 2, zero
        push 2, x
        jmp order
silent: mov y, 1
        push 2, y
        jmp order

size:   st zero, [my+1]         # counts words that go with command x, x ends 0 for mode code 2
        and p, x, 31
        shr x, 5
        and x, 31
        beq x, 0, code
        beq x, 31, code
        bne p, 0, some
        mov p, 32
some:   st p, [my]
        jr y
code:   shr x, p, 4             # codes from 16 on have one word
        st x, [my]
        xor x, p, 2
        jr y

first:  st y, [my+2]            # a command or status after silence, z handles a bad one
        st z, [my+4]
        mov h, hush
hush:   guard ui1 high
        wire in=ui0 ck=ui0
        mode inv_ck
        mov p, 30
        do 1 { now: }
        do 1 { high: }          # both wires low
        guard off
        ld h, [my+4]
        mode
        beq q, 0, ever
        mode limit
ever:   do 1 { rise: }
        mode limit
        mov p, 75
        mov q, 30
        do 1 { p: ; edge: get is1 }
        jmp word
next:   st y, [my+2]            # a data word right behind another word
        mov p, 105
        do 1 { p: ; edge: get is0 }
word:   mov p, 105              # sync and half a bit, less a quarter
        do 1 { p: ; edge: get }
        mov p, 45
        mov x, io
        do 15 { p: ; edge: get }
        shl x, 15
        mov y, io
        or x, y
        do 1 { p: ; edge: get }
        mov y, io
        par z, x, 0xffff
        xor z, y
        claim z == 1
        ld y, [my+2]
        jr y

send:   sync                    # word x after p clocks, z is 1 for a command or status sync
        mode diff
        wire ck=uo1 out=uo0
        mov q, 90
        mov io, z
        do 1 { p: put ; q: putn }
        shr z, x, 15
        mov io, z
        mov p, 30
        do 1 { q: put ; p: putn }
        mov io, x
        do 15 { p: put ; p: putn }
        par z, x, 0xffff
        xor z, 1
        mov io, z
        do 1 stream { p: put ; p: putn }
        jr y

words:  st y, [my+5]
load:   ld z, [my]
        beq z, 0, empty
        sub z, 1
        st z, [my]
        ld z, [my+1]
        ld x, [z+OUT]
        add z, 1
        st z, [my+1]
        mov z, 0
        jal y, send
        jmp load
empty:  ld y, [my+5]
        jr y

begin:  mode diff
        wire ck=uo1 out=uo0
        do 1 { now: d0 c0 }
        jr y
quiet:  mov p, 30               # lets a last half bit end, then both wires low
        do 1 { p: d0 c0 }
        jr y
