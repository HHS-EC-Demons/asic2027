# receiver for an 8 bit parallel bus, data uio0 to uio7, rising clk ui0, select ui1
# 16 bytes fill 8 words, word n from wire n with first byte in its high bit, and words 0 to 127 keep last 256 bytes
# queue 0 gives number of first word for each 16 bytes, and a select which rises drops bytes after them
# clk has to rest while select is high

        mov z, 7
more:   spawn wire
        dec z, more
        wire in=uio0 ck=ui0
        jmp off
wire:   or pins, z, 8 << 5 | 31 << 10   # in uio number z, ck ui0, no out

off:    idle
        guard off
        do 16 stream { rise: get }      # ready before select falls
poll:   mov x, pins
        bset x, 9, poll
        mov h, off
        guard ui1 high
word:   st io, [z]
        and x, z, 7
        bne x, 0, step
        push 0, z
step:   add z, 8
        and z, 127
        jmp word
