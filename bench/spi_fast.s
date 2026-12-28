# spi controller for fast parts, high bit first, any mode, takes two threads
# queue 0 takes a byte plus 0x100 on its last byte, queue 1 gives each byte read
# sck uio3, mosi uio1, miso uio2, cs uio0
# a second thread reads miso one clock before each closing edge it sees on sck, so slow pads and parts get
# almost a whole bit of time in modes 0 and 2
.equ HALF 2
.equ PHASE 0            # clock phase
.equ INV 0              # 2 inverts sck for modes 2 and 3

        wire in=uio2 ck=uio3 out=uio1
        mov mode, INV
        mov p, HALF
        pin uio0, high
        do 1 { now: c0 d0 }
        spawn hear
idle:   pull x, 0
        pin uio0, low
        jmp send
next:   pull x, 0
send:   mov io, x
        bset stat, 2, taken     # a running burst takes it with no gap
        jmp way+2*PHASE
way:    do 8 stream now { p: put c0 ; p: c1 }
        jmp taken
        do 8 stream now { p: put c1 ; p: c0 }
taken:  bclr x, 8, next
        sync
        jmp rest+2*PHASE
rest:   do 1 { p: c0 ; p: }
        jmp off
        do 1 { p: }
off:    pin uio0, high
        jmp idle

hear:   do 8 stream { fall: get }
take:   and x, io, 255
        push 1, x
        jmp take
