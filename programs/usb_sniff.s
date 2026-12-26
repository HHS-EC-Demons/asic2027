# usb full speed listener, d+ uio0, d- uio1, 5 clocks per bit
# queue 1 gives two words per packet, where it starts and its length in bytes, plus 0x8000 if it is bad
# packets fill a ring of words 256 to 511, one byte per word, from pid to crc
# polynomial slot 0 must hold 0x14 for crc 5, slot 1 holds 0xa001 for crc 16 after reset
.equ RX 8+16+128+6*512  # mode lsb nrzi sync stuff=6
.equ END 0
.equ LAST 0x100         # marks end of a packet on queue 3

        spawn keep
        wire in=uio0 ck=uio1
        spawn watch
        mov h, next
        jmp next
short:  mode                    # a sync broke off, so forget its limit
next:   mov q, 14
        do 1 { rise: }          # d- rises at bits 0, 2, 4 and 6 of a sync
        mode limit
        do 2 stream { rise: get }
        mov h, short
        mov p, 22-14            # from bit 4 of a sync to middle of a first pid bit
        mov y, io
        idle                    # before bit 6, and its limit still counts as time spent
        mov mode, RX            # bit 6 has begun, and bit 7 begins without an edge
        do 8 stream { p: get ispair }
        mov p, 5
        mov q, 2
        mov h, next
        mov y, io
        xor y, 1                # first bit was held against j, not k
byte:   push 3, y
        mov y, io
        jmp byte

watch:  mov h, low              # both wires low end a packet, or an error inside it
        mov p, 4
        do 1 { now: }
        do 16 stream { p: ispair }
        sync
low:    mov p, 24               # past both low bits, and hear stores a last byte first
        mov y, LAST
        push 3, y
        do 1 { p: }
        jmp watch

keep:   mov z, 256
fresh:  mov q, z
        mov y, 0
        mov x, 0xffff
        pull p, 3
        bge p, LAST, fresh
        jmp store
more:   pull p, 3
        bge p, LAST, judge
        crc p, 8, slot1
store:  st p, [z]
        add y, 1
        add z, 1
        and z, 255
        or z, 256
        jmp more

judge:  st z, [END]
        push 1, q
        mov z, q
        ld p, [z]
        shr z, p, 4
        xor z, p
        and z, 15
        bne z, 15, spoilt       # upper half of a pid inverts its lower half
        and p, 3
        beq p, 1, token
        beq p, 3, data
        beq y, 1, good          # handshake
        jmp spoilt
data:   xor x, 0xb001
        beq x, 0, good
        jmp spoilt
token:  bne y, 3, spoilt
        mov x, 31
        add z, q, 1
        and z, 255
        ld p, [z+256]
        crc p, 8
        add z, 1
        and z, 255
        ld p, [z+256]
        crc p, 8
        beq x, 6, good
spoilt: or y, 0x8000
good:   push 1, y
        ld z, [END]
        jmp fresh
