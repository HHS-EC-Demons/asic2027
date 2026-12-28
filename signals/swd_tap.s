# swd listener, swclk uio0, swdio uio1, drives neither
# queue 2 gives three bits of each answer, first one high, and two words of data after a 4, low half first

        spawn deep
        mark uio0
        rewind 4
        wire in=tape1 ck=tape0
        mov p, 0                # 1 once a host turned overrun detection on
reset:  mov z, 0                # last bits
        mov q, 0                # ones in a row
        mode tape
bit:    do 1 { rise: get }
        mov x, io
        shl z, 1
        bclr x, 0, low
        add q, 1
        or z, 1
        and y, z, 0x83          # a request starts high, stops low and parks high
        bne y, 0x81, bit
        do 4 { rise: get }      # one clock without an owner, then an answer
        and y, io, 7
        push 2, y
        beq y, 4, good
        beq p, 0, reset
        bclr y, 2, turn         # with overrun detection data follows a wait and a fault too
        jmp reset
good:   bset z, 5, read
turn:   do 1 { rise: }          # a target lets go before a write
read:   mode lsb tape
        do 16 { rise: get }
        mov x, io
        do 16 { rise: get }
        bne y, 4, last
        push 2, x
        push 2, io
        and y, z, 0xff
        bne y, 0x95, last       # a write to ctrl/stat
        and p, x, 1
last:   do 1 { rise: get }      # parity
        mov y, io
        jmp reset
low:    bge q, 50, reset        # so many ones reset a line
        mov q, 0
        jmp bit
