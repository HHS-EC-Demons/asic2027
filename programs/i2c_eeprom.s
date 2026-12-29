# 24c02 eeprom at address ADDR, scl uio2, sda uio3, 256 bytes at data words 256 to 511
# written bytes wait in a page of 8, a stop moves them to memory
# then BUSY milliseconds pass without an answer
.equ ADDR 0x50
.equ BUSY 5
.equ STILL 4              # clocks, two more threads keep pulses of up to 50 ns out
.equ IMG 256
.word 0 0 0 0 0 0 0 0 0

        mode od
        mov p, STILL
        spawn scl
        spawn sda
        mov y, 0                # address of next byte
quiet:  mov h, quiet
        wire in=net0 ck=net1 out=uio3
        do 1 { now: dz }
        do 1 { fall: is1 }      # start, sda falls while scl is high
begin:  wire in=net1 ck=net0 out=uio3
        mov h, moved
        do 8 { rise: get ; fall: issame }
        mov x, io
        shr z, x, 1
        bne z, ADDR, quiet
        do 1 { now: d0 }
        do 1 { rise: ; fall: dz }
        bset x, 0, read
        do 8 { rise: get ; fall: issame }
        mov y, io
        do 1 { now: d0 }
        st zero, [0]            # an empty page
        st zero, [1]
        st zero, [2]
        st zero, [3]
        do 1 { rise: ; fall: dz }
        st zero, [4]
        st zero, [5]
        st zero, [6]
        st zero, [7]
        mov h, close
write:  do 8 { rise: get ; fall: issame }
        mov x, io
        and z, y, 7
        do 1 { now: d0 }
        or x, 0x100             # marks a byte to keep
        st x, [z]
        st x, [8]               # page is in use
        add z, 1
        do 1 { rise: ; fall: dz }
        and z, 7                # address wraps inside its page
        and y, 0xf8
        or y, z
        jmp write
read:   mov z, y
        mov h, quiet            # no ack ends a read
more:   ld io, [z+IMG]
        do 8 now { fall: put ; rise: }
        do 1 { fall: dz }
        add z, 1
        and z, 255
        mov y, z
        do 1 { rise: is0 }
        do 1 { fall: }
        jmp more
moved:  do 1 { now: get }       # sda moved while scl was high
        mov x, io
        bset x, 0, quiet        # sda rose, so stop
        jmp begin               # sda fell, so start again

close:  ld x, [8]
        beq x, 0, moved
        st zero, [8]
        do 1 { now: get }
        mov x, io
        bclr x, 0, begin        # a new start in place of a stop writes nothing
        and p, y, 0xf8
        mov q, 8
save:   sub z, q, 1
        ld x, [z]
        bclr x, 8, clean
        and x, 255
        add z, p
        st x, [z+IMG]
clean:  dec q, save
        mov p, 60000
        mov q, BUSY
        do 1 { now: }
wait:   do 1 { p: }
        dec q, wait
        jmp quiet

scl:    wire in=uio2 ck=uio2 out=net0
        jmp steady
sda:    wire in=uio3 ck=uio3 out=net1
steady: do 1 stream now { edge: ; p: dcopy }    # level a moment after each edge
        sync
