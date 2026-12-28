# spi listener, select uio0, clock uio1, one data wire uio2, drives none of these
# queue 1 gives each whole byte of a frame, high bit first
.equ EDGE 0             # 2 to sample on a fall

        wire in=uio2 ck=uio1
        mov mode, EDGE
        guard uio0 high         # a new frame starts a new byte
        mov h, frame
frame:  do 8 stream { rise: get }
byte:   push 1, io
        jmp byte
