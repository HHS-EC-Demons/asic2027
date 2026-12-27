# receiver for an 8 bit parallel bus, data uio0 to uio7, rising clk ui0, select ui1
# 16 bytes fill 8 words, word n from wire n with first byte in its high bit, and words 0 to 127 keep last 256 bytes
# queue 0 gives number of first word for each 16 bytes, and a select which rises drops bytes after them
# select has to stay low for 0.3 us or longer, and high for 1 us, and clk rests while select is high

        mov h, off
        mov q, word
        mov z, 7
more:   spawn wire
        dec z, more
        mov q, first
        wire in=uio0 ck=ui0
        jmp off
wire:   or pins, z, 8 << 5 | 31 << 10   # in uio number z, ck ui0, no out

off:    guard off
        do 16 stream { rise: get }      # ready before select falls
        and z, 127
poll:   mov x, pins
        bset x, 9, poll
        guard ui1 high
        jr q

word:   st io, [z]
        add z, 8
        mov io, x                       # leaves at once when select has risen
        and z, 127
        jmp word

first:  st io, [z]                      # wire 0 also tells a host
        push 0, z
        add z, 8
        mov io, x
        and z, 127
        jmp first
