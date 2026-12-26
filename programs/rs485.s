# rs-485 half duplex node, 8n1, di uo0, de uo1, ro ui0
# queue 0 takes bytes, plus 0x100 on its last byte, queue 1 gives bytes heard
# a byte heard with a bad stop bit has bit 15 set
.equ BIT 521

        mode lsb
        do 1 { now: }
        pin uo1, low
        spawn recv
send:   pull x, 0
        mov p, BIT
        mov h, quiet
        guard ui0 low
        do 1 { now: }
quiet:  do 12 { p: }            # no byte keeps a busy bus high for so long
        guard off
        pin uo1, high
        wire out=uo0
        do 2 now { p: d1 }      # drive one idle bit first
        mov p, BIT-1
byte:   and y, x, 0xff
        shl y, 1
        or y, 0x200             # start bit below, stop bit above
        mov io, y
        do 10 { now: put ; p: }
        bset x, 8, last
        pull x, 0
        jmp byte
last:   pin uo1, low            # stop bit just ended
        jmp send

recv:   wire in=ui0 ck=ui0 out=net0
        mov p, BIT
        mov q, BIT/2
        do 1 { now: d0 }
        spawn words
        mov h, find
find:   do 1 { fall: }
        do 1 { q: is0 }
bits:   do 8 { p: dflip }       # net0 flips in the middle of each bit
        do 1 { p: dflip ; fall: }       # next start may come at once after a stop bit
        do 1 { q: is0 }
        jmp bits

words:  wire in=ui0 ck=net0
        do 9 stream { edge: get }
word:   mov x, io
        and y, x, 0xff
        bset x, 8, good
        or y, 0x8000
good:   push 1, y
        jmp word
