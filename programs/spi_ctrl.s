# spi controller, high bit first
# queue 0 takes a byte plus 0x100 on its last byte, queue 1 gives each byte read
# sck uio3, mosi uio1, miso uio2, cs uio0
.equ HALF 30
.equ PHASE 0            # clock phase
.equ INV 0              # 2 inverts sck for modes 2 and 3

        wire in=uio2 ck=uio3 out=uio1
        mov mode, INV
        mov p, HALF
        mov y, PHASE
        pin uio0, high
        do 1 { now: c0 d0 }
idle:   pull x, 0
        pin uio0, low
byte:   mov io, x
        do 1 { now: }
        bset y, 0, late
        mov io, x
        do 8 now { p: put c0 ; p: c1 get }
        do 1 { p: c0 }
        jmp done
late:   mov io, x
        do 8 now { p: put c1 ; p: c0 get }
        do 1 { p: }
done:   and z, io, 255
        push 1, z
        bset x, 8, end
        pull x, 0
        jmp byte
end:    pin uio0, high
        jmp idle
