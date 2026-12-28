# i2c listener, scl uio0 and sda uio1, drives neither
# queue 1 gives each byte with its acknowledge last, 9 bits, and bit 15 marks a first one after a start

rest:   mov h, rest
        wire in=uio0 ck=uio1
        do 1 { fall: is1 }      # sda falls while scl is high
begun:  wire in=uio1 ck=uio0
        mov h, ended
        mov z, 0x8000
byte:   do 9 { rise: get ; fall: issame }
        or z, z, io
        push 1, z
        mov z, 0
        jmp byte
ended:  mov h, rest             # sda moved while scl was high
        do 1 { now: get }
        mov z, io
        bset z, 0, rest         # a stop
        jmp begun               # or a start again
