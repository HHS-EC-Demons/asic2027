# spi flash of 256 bytes, one thread answers, modes 0 and 3, cs uio0, mosi uio1, miso uio2, sck uio3
# bytes sit at data words 256 to 511, commands 9f 03 0b 05 06 04 02
.equ IMG 256
.equ SR 0               # status, bit 1 write enabled, bit 0 busy
.word SR 0

        wire ck=uio0 out=uio2
        spawn letgo
start:  guard off
        wire ck=uio0
        mov h, start
        do 1 { fall: }
        wire in=uio1 ck=uio3 out=uio2
        guard uio0 high                 # a frame ends when select rises
        do 8 { rise: get }
        mov x, io
        beq x, 0x03, read
        beq x, 0x9f, ident
        beq x, 0x05, state
        beq x, 0x0b, fast
        beq x, 0x06, wren
        beq x, 0x04, wrdi
        beq x, 0x02, prog
rest:   do 16 { rise: }
        jmp rest

read:   do 16 { rise: }
        do 8 { rise: get }
        mov z, io
        ld io, [z+IMG]
give:   do 8 stream now { rise: put }
more:   add z, 1
        and z, 255
        ld io, [z+IMG]
        jmp more

fast:   do 16 { rise: }
        do 8 { rise: get }
        mov z, io
        do 8 { rise: }
        ld io, [z+IMG]
        jmp give

ident:  mov io, 0x0102
        do 16 stream now { rise: put }
        mov io, 0x1500
        sync
        jmp rest

state:  ld io, [SR]
        do 8 stream now { rise: put }
poll:   ld io, [SR]
        jmp poll

wren:   mov x, 2
        st x, [SR]
        jmp rest
wrdi:   mov x, 0
        st x, [SR]
        jmp rest

prog:   do 16 { rise: }
        do 8 { rise: get }
        mov z, io
        ld x, [SR]
        bclr x, 1, rest
        mov h, wrote
byte:   do 8 { rise: get }
        mov x, io
        st x, [z+IMG]
        add z, 1
        and z, 255
        jmp byte
wrote:  mov x, 0
        st x, [SR]
        jmp start

letgo:  do 1 stream { rise: dz }        # miso goes free as soon as select rises
        sync
