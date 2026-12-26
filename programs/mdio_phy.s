# mdio target for clause 22 and 45, mdc uio2, mdio uio3
# clause 22 registers sit at words 0 to 31, and clause 45 ones of device DEV at 32 to 95, address modulo 64
.equ PHY 5
.equ DEV 3
.equ C45 32

        wire in=uio3 ck=uio2 out=uio3
        mov y, 0                # clause 45 address
        do 1 { now: dz }
hunt:   mov h, hunt             # 32 ones come before a frame
        do 16 { rise: is1 }
        do 16 { rise: is1 }
        mov h, start
ones:   do 1 { rise: is1 }
        jmp ones

start:  mov h, hunt
        do 8 { rise: get }      # clause, operation, phy
        mov x, io
        beq x, 0xc0+PHY, read
        beq x, 0xa0+PHY, write
        sub z, x, PHY
        bge z, 128, hunt
        do 5 { rise: get }
        and z, 31
        bne z, 0, hunt
        mov z, io
        bne z, DEV, hunt
        bset x, 6, get45
        do 2 { rise: }          # turnaround
        bset x, 5, put45
        do 16 { rise: get }
        mov y, io
        jmp hunt
put45:  do 16 { rise: get }
        mov x, io
        and z, y, 63
        st x, [z+C45]
        jmp hunt
get45:  do 1 { rise: d0 }
        and z, y, 63
        ld io, [z+C45]
        do 16 { rise: put }
        bset x, 5, release      # a plain read keeps its address
        add y, 1
release: do 1 { rise: dz }
        jmp hunt

read:   do 5 { rise: get }
        mov z, io
        do 1 { rise: d0 }
        ld io, [z]
        do 16 { rise: put }
        jmp release

write:  do 5 { rise: get }
        mov z, io
        do 2 { rise: }
        do 16 { rise: get }
        mov x, io
        st x, [z]
        jmp hunt
