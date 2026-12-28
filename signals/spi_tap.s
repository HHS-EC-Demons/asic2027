# spi listener for clocks up to 5 MHz, select uio0, clock uio1, one data wire uio2, drives none of these
# queue 2 gives each whole byte of a frame, high bit first
.equ EDGE 0             # 2 to sample on a fall
.equ TAPE 8192

        spawn deep
        mark uio0
        rewind 4
        mov h, rest
        jmp begun               # a select which rests low has no edge
rest:   guard off
        mode tape
        wire in=tape2 ck=tape0
        do 1 { fall: }
begun:  mov mode, EDGE+TAPE
        wire in=tape2 ck=tape1
        guard tape0 high        # a new frame starts a new byte
byte:   do 8 { rise: ; now: get }
        push 2, io
        jmp byte
