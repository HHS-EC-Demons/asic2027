# jtag target with a 4 bit instruction register, tms uio0, tdi uio1, tdo uio2, tck uio3
# IDCODE 2, DATA 8 for a 32 bit register at words REG and REG+1, any other is bypass
# each tap state is a place in this program, where tms low falls through and tms high goes to h
# word REG+2 becomes nonzero after an update of DATA
# mode turns tck over, so fall is a rise of tck, and high fires at once if tck is low already
# net0 blinks after a rise with tms high, which ends a shift, while all other bursts have ended by then
# at most 7 instructions follow a rise of tck, so this program holds 500 kHz beside 12 busy threads
.equ ID_LOW 0x9477
.equ ID_HIGH 0x4ba0
.equ REG 0
.word REG 0 0 0

        wire in=uio0 ck=uio3 out=net0
        spawn echo
        mode inv_ck
        guard net0 high
        mov p, 1
reset:  wire in=uio0 ck=uio3 out=uio2
        mov q, idcode                   # q is a place which loads what this instruction shows
        mov h, reset
        do 1 { fall: is0 }
idle:   mov h, seldr
stay:   do 1 { fall: is0 }
        jmp stay
seldr:  mov h, selir
        do 1 { fall: is0 }
        jr q                            # capture dr
data:   ld x, [REG]
        ld y, [REG+1]
        jmp capdr
idcode: mov x, ID_LOW
        mov y, ID_HIGH
capdr:  mov h, ex1dr
        do 1 { fall: is0 }
shdr:   mov h, ex1dr
        wire in=uio1 ck=uio3 out=uio2
        mov io, x
        do 1 stream { high: put ; fall: get }
        jmp dbit
one:    crc x, 1, wide                  # shifts all 32 bits, as x cancels its own low bit
        or y, 0x8000
dbit:   shr io, x, 1                    # next bit out is ready one clock early
        bset io, 0, one
        crc x, 1, wide
        jmp dbit
ex1dr:  wire in=uio0 ck=uio3 out=uio2
        mov h, upddr
        do 1 { now: dz ; fall: is0 }
        mov h, ex2dr                    # pause dr
padr:   do 1 { fall: is0 }
        jmp padr
ex2dr:  mov h, upddr
        beq q, bypass, ex2by
        do 1 { fall: is0 }
        jmp shdr
upddr:  bne q, data, leave
        st x, [REG]
        st y, [REG+1]
        st q, [REG+2]
        mov h, seldr
        do 1 { fall: is0 }
        jmp idle

bypass: mov x, 0
        mov h, ex1dr
ex2by:  do 1 { fall: is0 }
        wire in=uio1 ck=uio3 out=uio2
        mov h, ex1by
        mov io, x
        do 1 { high: put }
        do 16 stream { fall: get ; high: put }
        mov io, x                       # any word keeps this burst going
keep:   mov io, io
        jmp keep
ex1by:  mov x, pins                     # last bit in is first one out after a pause
        shr x, 1
        and x, 1
        jmp ex1dr

selir:  mov h, reset
        do 1 { fall: is0 }
        mov x, 1                        # capture ir
        mov h, ex1ir
        do 1 { fall: is0 }
shir:   mov h, ex1ir
        wire in=uio1 ck=uio3 out=uio2
        mov io, x
        do 1 stream { high: put ; fall: get }
        jmp ibit
high:   shr x, 1
        or x, 8
ibit:   shr io, x, 1
        bset io, 0, high
        shr x, 1
        jmp ibit
ex1ir:  wire in=uio0 ck=uio3 out=uio2
        mov h, updir
        do 1 { now: dz ; fall: is0 }
        mov h, ex2ir                    # pause ir
pair:   do 1 { fall: is0 }
        jmp pair
ex2ir:  mov h, updir
        do 1 { fall: is0 }
        jmp shir
updir:  mov q, bypass
        bne x, 2, notid
        mov q, idcode
notid:  bne x, 8, leave
        mov q, data
leave:  mov h, seldr
        do 1 { fall: is0 }
        jmp idle

echo:   do 16 stream { rise: dcopy ; now: d0 }
        sync
