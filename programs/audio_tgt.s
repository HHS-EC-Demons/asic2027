# i2s and tdm target that sends and receives, sck uio0, ws uio1, data out uio2, data in uio3
# ws is low for first half of a frame, and data starts one sck after ws moves
# 16 bit words leave from a ring of 64 at OUT and arrive in a ring of 64 at IN
# both rings start over when sck stops for LIMIT clocks, POS shows where next word will arrive
.equ BITS 64            # sck per frame, 32, 64 or 128
.equ LIMIT 300
.equ OUT 256
.equ IN 320
.equ POS 0
.word POS 0

        mov q, LIMIT
        spawn recv

send:   jal y, find
        do 8 { rise: }                  # rest of this frame
skip:   do 16 { rise: }
        dec x, skip
        do 6 { rise: }
        mov h, send
        do 1 { rise: ; fall: }
        ld io, [z+OUT]
        do 16 stream { fall: put }
next:   add z, 1
        and z, 63
        ld io, [z+OUT]
        jmp next

recv:   jal y, find
        do 4 { rise: }
        wire in=uio3 ck=uio0
wait:   do 16 { rise: }
        dec x, wait
        do 12 { rise: }
        do 16 stream { rise: get }
        mov h, recv
word:   mov x, io
        st x, [z+IN]
        add z, 1
        and z, 63
        st z, [POS]
        jmp word

# returns after first rising sck with ws low, with sck limit on
find:   mode limit
        wire in=uio1 ck=uio0 out=uio2
        mov z, 0
        mov x, BITS/16-1
        mov h, high
high:   do 1 { rise: is1 }
        mov h, low
low:    do 1 { rise: is0 }
        jr y
