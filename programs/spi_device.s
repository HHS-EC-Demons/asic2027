# spi target whose answers come from a host, in any mode
# queue 2 takes a byte for each byte of a frame, plus 0x100 on its last one, queue 3 gives each byte heard
# sck uio3, mosi uio1, miso uio2, cs uio0
.equ PHASE 0            # clock phase
.equ INV 0              # 2 inverts sck for modes 2 and 3

        mov h, start
        mov z, PHASE
start:  guard off
        mov mode, 0
        wire in=uio1 ck=uio0 out=uio2
        do 1 { now: dz }
        pull y, 2               # a first answer is ready before select falls
        do 1 { fall: }
        wire in=uio1 ck=uio3 out=uio2
        mov mode, INV
        guard uio0 high         # a frame is over once select rises
byte:   mov io, y
        bset z, 0, late
        do 8 now { fall: put ; rise: get }
        jmp done
late:   do 8 now { rise: put ; fall: get }
done:   and x, io, 255
        push 3, x
        bset y, 8, rest
        pull y, 2
        jmp byte
rest:   do 1 { edge: }
        jmp rest
