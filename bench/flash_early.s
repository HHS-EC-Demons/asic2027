# spi flash of 256 bytes, one thread answers as soon as bits of a command tell, and nothing guesses
# modes 0 and 3, cs uio0, mosi uio1, miso uio2, sck uio3, bytes sit at data words 256 to 511
# commands 9f 03 0b 05 06 04 02, where a second thread does all writes
.equ IMG 256
.equ SR 0               # status, bit 1 write enabled, bit 0 busy
.word SR 0

        wire ck=uio0 out=uio2
        spawn letgo
        spawn recv
        mov p, 0                # no wait after a rise of select
        mov h, start
start:  guard off               # after each frame, and after a bit which fits no command
        wire ck=uio0
        do 1 { high: }
        do 1 { fall: }
        wire in=uio1 ck=uio3 out=uio2
        guard uio0 high
        do 1 { rise: get }
        bset io, 0, ident
        do 3 { rise: is0 }
        do 1 { rise: get }
        bset io, 0, fast
        do 1 { rise: get }
        bset io, 0, state

read:   do 2 { rise: is1 }
        do 16 { rise: }
        do 8 { rise: get }
        mov z, io
        ld io, [z+IMG]
        do 8 stream now { rise: put }
more:   add z, 1
        and z, 255
        ld io, [z+IMG]
        jmp more

fast:   do 1 { rise: is0 }
        do 2 { rise: is1 }
        do 16 { rise: }
        do 8 { rise: get }
        mov z, io
        do 8 stream now { rise: put }   # zeros in a dummy byte
        ld io, [z+IMG]
        jmp more

# a claim on a last bit also sends a first bit of a reply, which is 0 here
ident:  do 2 { rise: is0 }
        do 4 { rise: is1 }
        do 1 { rise: is1 d0 }
        do 6 stream { rise: put }       # starts empty, which sends 000000
        mov io, 0x20                    # rest of 01 02 15 in sixes
        mov io, 0x10
        mov io, 0x2a
        sync
        jmp start

state:  do 1 { rise: is0 ; rise: is1 d0 }
        do 4 stream { rise: put }       # starts empty, which sends 0000
show:   ld x, [SR]
        shl io, x, 1
        mov io, 0
        jmp show

letgo:  do 1 stream { rise: dz }        # miso goes free as soon as select rises
        sync

recv:   mov h, ready
ready:  idle
        guard off
        wire ck=uio0
        do 1 { fall: }
        wire in=uio1 ck=uio3
        do 8 stream { rise: get }
        guard uio0 high
        mov x, io
        beq x, 0x06, wren
        beq x, 0x04, wrdi
        bne x, 0x02, ready
        ld x, [SR]
        bclr x, 1, ready
        mov x, io
        mov x, io
        mov z, io
        mov h, wrote
byte:   mov x, io
        st x, [z+IMG]
        add z, 1
        and z, 255
        jmp byte
wrote:  mov x, 0
        st x, [SR]
        jmp recv
wren:   mov x, 2
        st x, [SR]
        jmp ready
wrdi:   mov x, 0
        st x, [SR]
        jmp ready
