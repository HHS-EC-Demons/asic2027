# spi target, mode 0, 16 registers of 8 bits at data words 0 to 15
# first byte is a register number, plus 0x80 to read, later bytes move data
# sck uio3, mosi uio1, miso uio2, cs uio0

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
        mov x, io
        and z, x, 15
        bset x, 7, read
write:  do 8 { rise: get }
        mov x, io
        st x, [z]
        add z, 1
        and z, 15
        jmp write
read:   mode inv_ck             # a next bit goes out once sck is low, and sck rises at a fall here
more:   ld io, [z]
        do 8 { high: put ; fall: }
        add z, 1
        and z, 15
        jmp more
