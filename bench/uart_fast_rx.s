# uart receiver for one format, 8 data bits and no parity, from ui0 to queue 1
# play of tape stops while this thread computes, so bytes may follow with no gap until 511 changes wait
.equ BIT 3              # clocks per bit, 2 only for a sender at same rate

        mark ui0
        rewind 1
        wire in=tape0 ck=tape0
        mode tape lsb
        mov p, BIT
        mov q, BIT/2
next:   do 1 { fall: ; q: }     # from here to middle of each bit takes whole bits
        do 8 { p: get }
        push 1, io
        jmp next
