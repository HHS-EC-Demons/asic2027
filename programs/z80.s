# port for a z80 bus, d0 to d7 on uio0 to uio7, holds a cpu by /wait uo1 until its data is ready
# /iorq ui0, /rd ui1, /wr ui2, /m1 ui3, a0 ui4, /int uo0
# an outside gate passes /iorq for these two addresses, and always while /m1 is low
# a0 low is data, queue 0 takes bytes for a cpu to read, queue 1 gives bytes from a cpu
# a0 high reads as state, bit 0 a byte waits, bit 2 room to write, and a write there gives 0x100 more
# /int goes low for each new byte until a cpu takes a vector or that byte
.equ VECTOR 0x40
.equ OUT 0
.equ STATE 1
.equ BYTE 2
.word STATE 4
.word BYTE 0

        pin net0, low           # pulse, OUT is ready
        pin net1, low           # pulse, a cpu took a byte
        spawn feed
        spawn two
        spawn four
        spawn six
        spawn eight

        wire ck=ui0 out=uo1
next:   mov p, 6
        do 1 { fall: d0 ; p: }  # other wires may come 100 ns later
        mov x, pins
        bclr x, 11, ack
        bclr x, 9, read
        and y, x, 255
        bclr x, 12, give
        or y, 0x100
give:   push 1, y
        jmp go
ack:    pin uo0, high
        mov y, VECTOR
        jmp show
read:   ld y, [STATE]
        and x, 0x1800
        or x, y
        bset x, 12, show
        bclr x, 0, old
        pin uo0, high           # before a cpu looks at /int again
old:    ld y, [BYTE]
show:   st y, [OUT]
        pin net0, high
        pin net0, low
        mov p, 30               # all wires hold their levels by then
        do 1 { now: ; p: }
go:     pin uo1, high
        do 1 { rise: }
        bne x, 0x0805, next     # a byte was there and got read
        mov y, 4
        st y, [STATE]
        pin net1, high
        pin net1, low
        jmp next

feed:   wire ck=net1
fresh:  pull x, 0
        st x, [BYTE]
        mov x, 5
        st x, [STATE]
        pin uo0, low
        do 1 { now: }
        do 1 { rise: }
        jmp fresh

# each drives two data wires, and both go free once /iorq is high
two:    wire ck=net0 out=uio0
        do 1 { rise: }
        ld x, [OUT]
        mov io, x
        do 1 { now: put }
        bset x, 1, two1
        pin uio1, low
        jmp two2
two1:   pin uio1, high
two2:   wire ck=ui0 out=uio0
        do 1 { rise: dz }
        pin uio1, off
        jmp two

four:   wire ck=net0 out=uio2
        do 1 { rise: }
        ld x, [OUT]
        shr x, 2
        mov io, x
        do 1 { now: put }
        bset x, 1, four1
        pin uio3, low
        jmp four2
four1:  pin uio3, high
four2:  wire ck=ui0 out=uio2
        do 1 { rise: dz }
        pin uio3, off
        jmp four

six:    wire ck=net0 out=uio4
        do 1 { rise: }
        ld x, [OUT]
        shr x, 4
        mov io, x
        do 1 { now: put }
        bset x, 1, six1
        pin uio5, low
        jmp six2
six1:   pin uio5, high
six2:   wire ck=ui0 out=uio4
        do 1 { rise: dz }
        pin uio5, off
        jmp six

eight:  wire ck=net0 out=uio6
        do 1 { rise: }
        ld x, [OUT]
        shr x, 6
        mov io, x
        do 1 { now: put }
        bset x, 1, eight1
        pin uio7, low
        jmp eight2
eight1: pin uio7, high
eight2: wire ck=ui0 out=uio6
        do 1 { rise: dz }
        pin uio7, off
        jmp eight
