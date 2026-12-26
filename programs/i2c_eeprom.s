# 24c02 eeprom at address ADDR, scl uio2, sda uio3, 256 bytes at data words 256 to 511
# written bytes wait in a page of 8, a stop moves them to memory
# then BUSY milliseconds pass without an answer
.equ ADDR 0x50
.equ BUSY 5
.equ IMG 256
.word 0 0 0 0 0 0 0 0 0

        mode od
        mov y, 0                # address of next byte
quiet:  mov h, quiet
        wire in=uio2 ck=uio3 out=uio3
        do 1 { now: dz }
        do 1 { fall: is1 }      # start, sda falls while scl is high
begin:  wire in=uio3 ck=uio2 out=uio3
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
        do 1 { rise: ; fall: dz }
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
        ld io, [z+IMG]
        mov h, quiet            # no ack ends a read
        do 8 now { fall: put ; rise: }
        add y, 1
        do 1 { fall: dz ; rise: is0 }
        and y, 255
        do 1 { fall: }
        jmp read
moved:  mov x, pins             # sda moved while scl was high
        bset x, 3, quiet        # sda rose, so stop
        jmp begin               # sda fell, so start again

close:  ld x, [8]
        beq x, 0, moved
        st zero, [8]
        mov x, pins
        bset x, 3, keep
        st zero, [0]            # a new start in place of a stop writes nothing
        st zero, [1]
        st zero, [2]
        st zero, [3]
        st zero, [4]
        st zero, [5]
        st zero, [6]
        st zero, [7]
        jmp begin
keep:   and p, y, 0xf8
        mov q, 8
save:   sub z, q, 1
        ld x, [z]
        st zero, [z]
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
