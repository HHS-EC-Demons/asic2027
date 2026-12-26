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
