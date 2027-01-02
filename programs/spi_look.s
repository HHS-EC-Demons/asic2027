# spi target, mode 0, an spi controller looks into our data memory and changes nothing
# first byte picks a word, counted from AT, then each 16 bits are a word, high bit first
# sck uio3, mosi uio1, miso uio2, cs uio0
.equ AT 0

        mov h, start
        mov p, 1
start:  guard off
        mode
        wire in=uio1 ck=uio0 out=uio2
        do 1 { now: dz }
        do 1 { fall: }          # select
        wire in=uio1 ck=uio3 out=uio2
        guard uio0 high         # select must stay low, or this frame is over
        do 8 { rise: get }
        mov z, io
        mode inv_ck             # a next bit goes out once sck is low, and sck rises at a fall here
more:   ld io, [z+AT]
        do 16 { high: put ; fall: }
        add z, 1
        jmp more
