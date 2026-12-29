# jtag target for fast hosts, tms uio0, tdi uio1, tdo uio2, tck uio3
# same registers as programs/jtag_tap.s, but a host first writes polynomials 8 and 0x80000000,
# so one step of a crc shifts a register down by one bit and puts tdi on top
# after a rise of tck with tms high net0 is high for one clock, which fails any burst here,
# so each tap state falls through on tms low and goes to h on tms high
.equ ID_LOW 0x9477
.equ ID_HIGH 0x4ba0
.word 0 0 0 0

        mov p, 1
        pin net0, low
        wire in=uio0 ck=uio3 out=net0
        spawn echo
        wire in=uio1 ck=uio3 out=uio2
        guard net0 high
reset:  mov q, idcode
        mov h, reset
        do 1 { rise: ; p: }
idle:   mov h, seldr
stay:   do 1 { rise: ; p: }
        jmp stay

seldr:  mov h, selir
        jr q                            # to what this instruction captures
idcode: mov x, ID_LOW
        mov y, ID_HIGH
        do 1 { rise: ; fall: }          # up to a middle of capture dr
        mov io, x
        do 1 stream { fall: put ; rise: get }
        jmp shdr
data:   ld x, [0]
        ld y, [1]
        do 1 { rise: ; fall: }
        mov io, x
        do 1 stream { fall: put ; rise: get }
shdr:   mov h, ex1dr
        shr io, x, 1                    # next bit out is ready one clock early
dbit:   xor z, io, x
        crc z, 1, slot1, wide
        shr io, x, 1
        jmp dbit
ex1dr:  pin uio2, off
        mov h, upddr
        do 1 { rise: ; p: }
        mov h, ex2dr                    # pause dr
padr:   do 1 { rise: ; p: }
        jmp padr
ex2dr:  do 1 { fall: }
        mov io, x
        do 1 stream { fall: put ; rise: get }
        mov h, upddr
        shr io, x, 1
        xor z, io, x                    # a bit came, so tms was low
        mov h, ex1dr
        crc z, 1, slot1, wide
        shr io, x, 1
        jmp dbit
upddr:  bne q, data, leave
        st x, [0]
        st y, [1]
        st q, [2]
leave:  mov h, seldr
        do 1 { rise: ; p: }
        jmp stay

bypass: mov y, 0
        do 1 { rise: ; fall: }
        mov h, ex1no
        do 1 { fall: d0 }
relay:  do 16 stream { rise: get ; fall: put }
        mov h, ex1by
        mov io, y                       # any word keeps this burst going
keep:   mov io, io
        jmp keep
ex1by:  mov y, pins                     # last bit in is first one out after a pause
ex1no:  pin uio2, off
        mov h, leave
        do 1 { rise: ; p: }
        mov h, ex2by
paby:   do 1 { rise: ; p: }
        jmp paby
ex2by:  do 1 { fall: }
        mov h, leave
        shr io, y, 1
        do 1 { fall: put }
        jmp relay

selir:  mov h, reset
        mov x, 1
        mov q, bypass                   # unless an update finds another
        do 1 { rise: ; fall: }
        mov io, x
        do 1 stream { fall: put ; rise: get }
        mov h, ex1ir
        shr io, x, 1
ibit:   xor z, io, x
        crc z, 1, slot0
        shr io, x, 1
        jmp ibit
ex1ir:  pin uio2, off
        mov h, updir
        do 1 { rise: ; p: }
        mov h, ex2ir                    # pause ir
pair:   do 1 { rise: ; p: }
        jmp pair
ex2ir:  do 1 { fall: }
        mov io, x
        do 1 stream { fall: put ; rise: get }
        mov h, updir
        shr io, x, 1
        xor z, io, x
        mov h, ex1ir
        crc z, 1, slot0
        shr io, x, 1
        jmp ibit
updir:  bne x, 2, notid
        mov q, idcode
notid:  bne x, 8, notdat
        mov q, data
notdat: mov h, seldr
        do 1 { rise: ; p: }
        jmp stay

echo:   do 1 stream { rise: dcopy ; p: d0 }
        sync
