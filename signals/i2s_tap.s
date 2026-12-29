# i2s listener for words of 32 bits, sck uio0, ws uio1, data uio2, drives none of these
# queue 1 gives each word in two halves, high one first

        wire in=uio1 ck=uio0
        do 1 { rise: get }
        mov x, io
find:   do 1 { rise: get }
        mov y, io
        xor y, x
        bclr y, 0, find         # a last bit of a word comes when ws moves
        wire in=uio2 ck=uio0
word:   do 16 { rise: get }
        push 1, io
        jmp word
