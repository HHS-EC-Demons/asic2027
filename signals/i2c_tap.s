# i2c listener, scl uio0 and sda uio1, drives neither
# queue 1 gives each byte with its acknowledge last, 9 bits, and bit 15 marks a first one after a start

        mark uio0
        mode tape
rest:   mov h, rest
        wire in=tape0 ck=tape1
        do 1 { fall: is1 }      # sda falls while scl is high
        do 1 { now: is1 }       # and scl does not fall with sda
begun:  wire in=tape1 ck=tape0
        mov h, ended
        mov z, 0x8000
byte:   mov x, 0
        mov y, 9
bit:    do 1 { rise: }
        do 1 { now: get ; fall: issame }        # sda may move as scl rises
        shl x, 1
        or x, x, io
        dec y, bit
        or x, z
        push 1, x
        mov z, 0
        jmp byte
ended:  mov h, rest             # sda moved while scl was high
        do 1 { now: get }
        mov z, io
        bset z, 0, rest         # a stop
        jmp begun               # or a start again
