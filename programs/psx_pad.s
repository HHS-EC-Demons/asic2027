# playstation digital pad, att uio0, cmd uio1, dat uio2, clk uio3, ack uio4, low bit first
# buttons are data word 0, 0 is pressed, dat and ack are open drain
.equ ACK 300            # clocks from a byte to its ack
.equ WIDTH 150          # clocks ack stays low
.word 0 0xffff

start:  guard off
        pin uio4, off
        mode od lsb
        wire ck=uio0 out=uio2
        mov h, start
        do 1 { now: dz }
        do 1 { fall: }
        wire in=uio1 ck=uio3 out=uio2
        guard uio0 high
        do 8 { rise: get }
        mov x, io
        bne x, 0x01, deaf               # not for a pad
        mov x, 0x41
        jal y, trade
        bne x, 0x42, deaf
        mov x, 0x5a
        jal y, trade
        ld x, [0]
        and x, 255
        jal y, trade
        ld x, [0]
        shr x, 8
        jal y, trade                    # last byte gets no ack
deaf:   do 16 { rise: }
        jmp deaf

# acks last byte, then trades another
trade:  mov p, ACK
        do 1 { now: ; p: }
        pin uio4, low
        mov p, WIDTH
        do 1 { now: ; p: }
        pin uio4, off
        mov io, x
        do 8 { fall: put ; rise: get }
        mov x, io
        jr y
