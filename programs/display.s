# spi display with a wire for data or command, cs uio0, sda uio1, d/c uio2, sck uio3
# queue 1 gives each byte it hears, plus 0x100 for data
start:  guard off
        mov h, start
        wire in=uio1 ck=uio0
        do 1 { fall: }
        wire in=uio1 ck=uio3
        guard uio0 high         # a frame is over once select rises
byte:   do 8 { rise: get }
        mov y, pins
        mov x, io
        shl y, 6                # d/c while a last bit came
        and y, 0x100
        or x, y
        push 1, x
        jmp byte
