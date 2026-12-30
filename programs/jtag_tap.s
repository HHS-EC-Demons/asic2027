# jtag target with a 4 bit instruction register, tms uio0, tdi uio1, tdo uio2, tck uio3
# IDCODE 2, DATA 8 for a 32 bit register at words REG and REG+1, any other is bypass
# each tap state is a place in this program, where tms low falls through and tms high goes to h
# word REG+2 becomes nonzero after an update of DATA
.equ ID_LOW 0x9477
.equ ID_HIGH 0x4ba0
.equ REG 0
.word REG 0 0 0

        wire in=uio0 ck=uio3 out=net0
        spawn echo
reset:  wire in=uio0 ck=uio3 out=uio2
        mov x, idcode
        st x, [my]
        mov h, reset
        do 1 { rise: is0 }
idle:   mov h, seldr
stay:   do 1 { rise: is0 }
        jmp stay
seldr:  mov h, selir
        do 1 { rise: is0 }
        ld x, [my]                      # capture dr, then load what this instruction shows
        jr x
idcode: mov y, ID_LOW
        mov z, ID_HIGH
        jmp capdr
data:   ld y, [REG]
        ld z, [REG+1]
capdr:  mov h, ex1dr
        do 1 { rise: is0 }
shdr:   mov h, ex1dr
        wire in=uio1 ck=uio3 out=uio2
        guard net0 high                 # tms was high on last rise
        mov io, y
        do 1 stream { fall: put ; rise: get }
dbit:   shr io, y, 1                    # next bit out is ready one clock early
        mov x, io
        shr y, 1
        bclr z, 0, low
        or y, 0x8000
low:    shr z, 1
        bclr x, 0, dbit
        or z, 0x8000
        jmp dbit
ex1dr:  guard off
        wire in=uio0 ck=uio3 out=uio2
        mov h, upddr
        do 1 { now: dz }
        do 1 { rise: is0 }
        mov h, ex2dr                    # pause dr
padr:   do 1 { rise: is0 }
        jmp padr
ex2dr:  mov h, upddr
        ld x, [my]
        beq x, bypass, ex2by
        do 1 { rise: is0 }
        jmp shdr
upddr:  ld x, [my]
        bne x, data, leave
        st y, [REG]
        st z, [REG+1]
        st x, [REG+2]
leave:  mov h, seldr
        do 1 { rise: is0 }
        jmp idle

bypass: mov y, 0
        mov h, ex1dr
ex2by:  do 1 { rise: is0 }
        wire in=uio1 ck=uio3 out=uio2
        mov h, ex1by
        guard net0 high
        mov io, y
        do 1 { fall: put }
        do 16 stream { rise: get ; fall: put }
        mov io, y                       # any word keeps this burst going
keep:   mov io, io
        jmp keep
ex1by:  mov y, pins                     # last bit in is first one out after a pause
        shr y, 1
        and y, 1
        jmp ex1dr

selir:  mov h, reset
        do 1 { rise: is0 }
        mov y, 1                        # capture ir
        mov h, ex1ir
        do 1 { rise: is0 }
shir:   mov h, ex1ir
        wire in=uio1 ck=uio3 out=uio2
        guard net0 high
        mov io, y
        do 1 stream { fall: put ; rise: get }
ibit:   shr io, y, 1
        mov x, io
        shr y, 1
        bclr x, 0, ibit
        or y, 8
        jmp ibit
ex1ir:  guard off
        wire in=uio0 ck=uio3 out=uio2
        mov h, updir
        do 1 { now: dz }
        do 1 { rise: is0 }
        mov h, ex2ir                    # pause ir
pair:   do 1 { rise: is0 }
        jmp pair
ex2ir:  mov h, updir
        do 1 { rise: is0 }
        jmp shir
updir:  mov x, bypass
        bne y, 2, notid
        mov x, idcode
notid:  bne y, 8, notdat
        mov x, data
notdat: st x, [my]
        jmp leave

echo:   do 16 stream { rise: dcopy }    # net0 holds tms from last rise
        sync
