# arinc 429, line a and line b both low in null
#   send  a uo0, b uo1, queue 0 takes two halves per word, low one first, bit 32 becomes odd parity
#   hear  a ui0, b ui1, queue 1 gives two halves per good word, low one first
# bit 1 is lowest, so a label sits in reverse in bits 1 to 8
.equ HALF 300           # clocks per half bit, 300 for 100 kbit/s, 2400 for 12.5 kbit/s
.equ GAP 4*2*HALF+HALF  # null after a word, 4 bits or more
.equ LOST 0             # words with a wrong length or parity

send:   mode lsb diff
        wire ck=uo1 out=uo0
        mov p, HALF
        do 1 { now: d0 c0 }
next:   pull x, 0
        pull y, 0
        par z, x, 0xffff
        and y, 0x7fff
        par q, y, 0xffff
        xor z, q
        xor z, 1
        shl z, 15
        or y, z
        mov io, x
        do 1 { now: }
        do 16 stream { p: put ; p: d0 c0 }
        mov io, y
        sync
        mov p, GAP
        do 1 { p: }
        mov p, HALF
        jmp next

hear:   st zero, [LOST]
fresh:  mov z, 0                # bits so far, low half in x, high half in y
        mov q, 3*HALF           # longest null inside a word
bit:    wire in=ui1 ck=ui0
        mov h, other
        mode limit
        beq z, 0, wait
        jmp rises
wait:   mode
rises:  guard ui1 high
        do 1 { rise: }          # line a first means 1
        guard off
        mov p, 0x8000
        jmp check
other:  guard off
        mode
        do 1 { now: get }
        mov p, io
        beq p, 0, ended         # neither line rose
        wire in=ui0 ck=ui1
        mov p, 0
check:  bge z, 16, upper
        shr x, 1
        or x, p
        jmp count
upper:  shr y, 1
        or y, p
count:  add z, 1
        mov h, lost
        mode limit
        mov p, HALF/2
        do 1 { p: get is0 }     # other line rests, this one falls soon
        mov p, io
        do 1 { fall: }
        jmp bit

ended:  bne z, 32, lost
        par p, x, 0xffff
        par q, y, 0xffff
        xor p, q
        beq p, 0, lost
        push 1, x
        push 1, y
        jmp fresh
lost:   guard off
        ld p, [LOST]
        add p, 1
        st p, [LOST]
        mov h, null
null:   guard ui1 high          # both lines rest for longer than inside a word
        wire ck=ui0
        mode inv_ck
        mov p, HALF+HALF/2
        do 1 { now: }
        do 1 { high: }
        guard off
        jmp fresh
