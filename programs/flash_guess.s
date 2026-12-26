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
        mov x, stat
        bclr x, 2, guess                # a clock far too fast has ended this stream
        mov io, 0
        guard uio0 high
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
        do 4 stream { rise: put }       # starts empty, which sends 0000
        guard uio0 high
show:   ld x, [SR]
        shl io, x, 1
        mov io, 0
        jmp show
not05:  mov io, 0x08
        do 8 { rise: isout put }
        jmp guess

# x becomes 8 clock periods, which tells if last address bit is seen before a stream starts
# net2 or net3 then ends one reader, and ends its rival with a frame
even:   wire in=uio1 ck=net0 out=uio2
        mov io, 3
        do 8 { rise: ismatch }
        mov x, t
        do 8 { rise: }
        sub x, t, x
        do 4 { rise: }
        blt x, 84, evenq
        do 4 { rise: }
        blt x, 100, evenm
        do 7 { rise: get }
        add z, io, io
        ld io, [z+IMG]
        do 8 stream { rise: put }
        jmp more
evenm:  do 7 { rise: get }
        jmp evenn                       # three clocks later
evenq:  do 4 { rise: }
        do 7 { rise: get }
evenn:  add z, io, io
        ld io, [z+IMG]
        do 8 stream now { rise: put }
more:   add z, 1
        and z, 255
        ld io, [z+IMG]
        jmp more

odd:    wire in=uio1 ck=net0 out=uio2
        guard net3 low
        mov io, 3
        do 8 { rise: ismatch }
        mov x, t
        do 8 { rise: }
        sub x, t, x
        do 4 { rise: }
        blt x, 84, oddq
        do 4 { rise: }
        blt x, 100, oddm
        do 7 { rise: get }
        add z, io, io
        ld io, [z+IMG+1]
        do 8 stream { rise: put }
        jmp oddt
oddm:   do 7 { rise: get }
        jmp oddn                        # three clocks later
oddq:   do 4 { rise: }
        do 7 { rise: get }
oddn:   add z, io, io
        ld io, [z+IMG+1]
        do 8 stream now { rise: put }
oddt:   add z, 1
        jmp more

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
pulse:  mov p, 16                       # end of a frame fails every guess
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

# sends fast reads, first bits go nowhere since only a dummy byte leaves time to look
send:   idle
        guard off
        mov h, send
        wire ck=uio0
        do 1 { high: }
        do 1 { fall: }
        wire ck=uio3
        do 8 stream now { rise: put }
        guard uio0 high
        mov io, 0
        mov io, 0
        mov io, 0
        mov io, 0
poll:   ld z, [ADDR]
        bset z, 15, poll
        bset z, 14, send
        ld io, [z+IMG]
        wire ck=uio3 out=uio2
next:   mov x, stat
        bclr x, 2, send                 # a clock far too fast has ended this stream
        add z, 1
        and z, 255
        ld io, [z+IMG]
        jmp next
