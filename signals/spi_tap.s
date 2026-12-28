# spi listener, select uio0, clock uio1, one data wire uio2, drives none of these
# queue 1 gives each whole byte of a frame, high bit first
.equ EDGE 0             # 2 to sample on a fall
.equ TAPE 8192
.equ SPEED 4            # clocks of play per clock while behind, 2 for a clock above 5 MHz

        mark uio0
        rewind SPEED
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
        push 1, io              # play stands still for a full queue, so a burst may be faster than a host
        jmp byte
