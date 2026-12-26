# spi flash of 256 bytes, modes 0 and 3, cs uio0, mosi uio1, miso uio2, sck uio3
# bytes sit at data words 256 to 511, commands 9f 03 0b 05 06 04 02
# six copies each guess a command, and hold its reply before that command is complete
# two of them guess last address bit of a read, and fetch both bytes before it arrives
# net0 is sck while selected, net2 and net3 end wrong guesses
.equ IMG 256
.equ SR 0               # status, bit 1 write enabled, bit 0 busy
.equ BUSY 600           # clocks a page program takes
.equ ADDR 1             # address of a fast read, or one of these
.equ WAIT 0x8000
.equ QUIT 0x4000
.word SR 0 QUIT

        wire ck=uio0 out=uio2
        spawn letgo
        spawn gate
        wire ck=uio0 out=net2
        spawn pulse
        mode inv_out
        wire ck=uio0 out=net3
        spawn pulse
        mode
        spawn hold2
        spawn hold3
        spawn recv
        spawn send

guess:  guard off
        wire ck=uio0
        do 1 { now: }
        do 1 { high: }                  # until select is high
        mov h, guess
        wire in=uio1 ck=net0
        do 1 { now: d0 }                # first command bit most copies expect
        guard net2 high
        fork 6
        add x, pick
        jr x
pick:   jmp ident
        jmp not9f
        jmp stat
        jmp not05
        jmp even
        jmp odd

# each put is one bit ahead, so last one is first bit of a reply
ident:  wire in=uio1 ck=net0 out=uio2
        do 1 { now: d1 }
        mov io, 0x3f
        do 8 { rise: isout put }
        do 2 stream { rise: putn }      # starts empty, which sends 11
        mov io, 2                       # rest of ef 40 16, inverted
        guard uio0 high
        mov io, 0
        mov io, 1
        mov io, 1
        mov io, 3
        mov io, 3
        mov io, 3
        mov io, 3
        mov io, 1
        mov io, 0
        mov io, 3
        sync
        jmp guess
not9f:  do 1 { now: d1 }                # a rival up to last bit keeps early puts off miso
        mov io, 0x3d
        do 8 { rise: isout put }
        jmp guess

stat:   wire in=uio1 ck=net0 out=uio2
        mov io, 0x0a
        do 8 { rise: isout put }
        do 2 stream { rise: put }
        mov io, 0
        guard uio0 high
show:   ld x, [SR]
        shr io, x, 1
        shl io, x, 1
        mov io, 0
        mov io, 0
        jmp show
not05:  mov io, 0x08
        do 8 { rise: isout put }
        jmp guess

# x becomes 8 clock periods, which tells if last address bit is here before its byte is fetched
even:   wire in=uio1 ck=net0 out=uio2
        mov io, 3
        do 8 { rise: ismatch }
        mov x, t
        do 8 { rise: }
        sub x, t, x
        do 4 { rise: }
        blt x, 81, evenq
        do 4 { rise: }
        do 7 { rise: get }
        blt x, 110, evenm
        add z, io, io
        do 1 { rise: is0 }
        ld io, [z+IMG]
        do 8 stream now { rise: put }
        guard uio0 high
more:   add z, 1
        and z, 255
        ld io, [z+IMG]
        jmp more
evenq:  do 4 { rise: }
        do 7 { rise: get }
evenm:  add z, io, io
        ld io, [z+IMG]
        do 8 stream now { rise: put }
        guard uio0 high
        jmp more

odd:    wire in=uio1 ck=net0 out=uio2
        guard net3 low
        mov io, 3
        do 8 { rise: ismatch }
        mov x, t
        do 8 { rise: }
        sub x, t, x
        do 4 { rise: }
        blt x, 81, oddq
        do 4 { rise: }
        do 7 { rise: get }
        blt x, 110, oddm
        add z, io, io
        do 1 { rise: is1 }
        ld io, [z+IMG+1]
        do 8 stream now { rise: put }
oddt:   guard uio0 high
        add z, 1
        jmp more
oddq:   do 4 { rise: }
        do 7 { rise: get }
oddm:   add z, io, io
        ld io, [z+IMG+1]
        do 8 stream now { rise: put }
        jmp oddt

# helpers, one thread each
letgo:  do 1 stream { rise: dz }
        sync
gate:   guard off
        wire ck=uio0 out=net0
        mov h, gate
        do 1 { now: d0 }
        do 1 { fall: }
        wire ck=uio3 out=net0
        do 1 stream { rise: d1 ; fall: d0 }
        guard uio0 high
        sync
pulse:  mov p, 10                       # end of a frame fails every guess
        do 1 { now: d0 }
        do 1 stream { rise: d1 ; p: d0 }
        sync
hold2:  wire in=uio1 ck=net0 out=net2
        guard net2 high
        jal y, count
        jmp hold2
hold3:  mode inv_in inv_out
        wire in=uio1 ck=net0 out=net3
        guard net3 low
        jal y, count
        jmp hold3
count:  mov h, again
again:  do 16 { rise: }
        do 14 { rise: }
        do 1 { rise: ; rise: dcopy }    # last address bit fails one of two readers
        guard off
        wire ck=uio0
        do 1 { high: }
        jr y

# receives every byte, runs writes, and passes on fast read addresses
recv:   idle                            # also drops a byte nobody read
        guard off
        mov y, QUIT
        st y, [ADDR]
        mov h, recv
        wire ck=uio0
        do 1 { fall: }
        wire in=uio1 ck=uio3
        do 8 stream { rise: get }
        guard uio0 high
        mov x, io
        beq x, 0x0b, fast
        ld z, [SR]
        bset z, 0, recv
        beq x, 0x06, wren
        beq x, 0x04, wrdi
        bne x, 0x02, recv
        bclr z, 1, recv
        mov x, io
        mov x, io
        mov z, io
        mov h, wrote
byte:   mov x, io
        st x, [z+IMG]
        add z, 1
        and z, 255
        jmp byte
wrote:  guard off
        spawn busy
        jmp recv
wren:   mov x, 2
        st x, [SR]
        jmp recv
wrdi:   mov x, 0
        st x, [SR]
        jmp recv
fast:   mov y, WAIT
        st y, [ADDR]
        mov x, io
        mov x, io
        st io, [ADDR]
drop:   mov x, io
        jmp drop
busy:   mov x, 1
        st x, [SR]
        mov p, BUSY
        do 1 { now: }
        do 1 { p: }
        mov x, 0
        st x, [SR]
        halt

# a pair for fast reads, one puts bits all along, and its rival keeps those off miso
# until it fails on last clock before a reply
send:   idle
        guard off
        mov h, send
        wire ck=uio0
        fork 2
        beq x, 1, rival
        do 1 { fall: }
        wire ck=uio3 out=uio2
        do 8 stream now { rise: put }
        guard uio0 high
        mov io, 0
        mov io, 0
        mov io, 0
        mov io, 0
poll:   ld z, [ADDR]
        bset z, 15, poll
        bset z, 14, quit
        ld io, [z+IMG]
        jmp more
quit:   fail
rival:  do 1 { fall: }
        wire ck=uio3                    # no input reads as 1
        mov io, 0xff
        do 8 stream { rise: put ismatch }
        guard uio0 high
        mov io, 0xff
        mov io, 0xff
        mov io, 0xff
        mov io, 0xfe
        sync
