# probe for a superh aud branch trace port, audck ui0, naudsync ui1, audata0 to audata3 on uio0 to uio3
# queue 0 gives each branch address, high half first, and leaves out one which a next branch cut short
# five threads note 16 clocks of a wire at a time, each in its own page, and only move on near an address
# main cuts addresses out of these notes, and a last thread puts their bits in order
# has to be started alone, since pages go by slot number
.equ DATA 256+1*16      # pages for audata0 to audata3
.equ LOW 256+5*16       # page for naudsync, with ones where low
.equ SPREAD 0           # bits 0 to 3 of a number go to bits 0, 4, 8 and 12
.equ HALVES 16          # last address
.equ PLACES 18          # nibbles of an address for each size, first one in bit 1
.equ BITS 22            # bits of a low half which change for each size
.equ HERE 26            # where notes go
.equ OLD 27             # notes main looks at, two in a row
.equ NEW 28
.equ LEFT 29
.equ SEEN 30
.equ SIZE 31
.word SPREAD 0x0000 0x0001 0x0010 0x0011 0x0100 0x0101 0x0110 0x0111
.word SPREAD+8 0x1000 0x1001 0x1010 0x1011 0x1100 0x1101 0x1110 0x1111
.word HALVES 0 0
.word PLACES 0x002 0x006 0x01e 0x1fe
.word BITS 0x000f 0x00ff 0xffff 0xffff
.word HERE 0 15 0
.word LOW+15 0

        mode lsb
        mov p, 0
        mov q, 0
        mov z, 0
        wire in=uio0 ck=net0
        spawn data
        wire in=uio1 ck=net0
        spawn data
        wire in=uio2 ck=net0
        spawn data
        wire in=uio3 ck=net0
        spawn data
        mode lsb inv_in
        wire in=ui1 ck=net0
        spawn audsync
        spawn build
        wire ck=ui0 out=net0
        spawn clock

next:   ld z, [NEW]
wait:   ld x, [HERE]
        xor x, z
        and x, 15
        beq x, 0, wait
        ld y, [z+LOW]
        shl y, 15
        ld z, [OLD]
        ld x, [z+LOW]
        shr z, x, 1
        or y, z
        xor x, 0xffff
        and y, x                # ones at each size nibble, naudsync is high there and then low
more:   beq y, 0, done
        sub x, y, 1
        and x, y
        st x, [LEFT]
        xor x, y                # first of them
        mov q, 0
        blt x, 0x100, nib
        shr x, 8
        add q, 8
nib:    blt x, 0x10, two
        shr x, 4
        add q, 4
two:    blt x, 4, one
        shr x, 2
        add q, 2
one:    shr x, 1
        add q, x                # its place, 0 to 15
        xor p, q, 15
        mov y, LOW
cut:    ld z, [OLD]
        or z, y
        ld x, [z]
        shr x, q
        ld z, [NEW]
        or z, y
        ld z, [z]
        shl z, 1
        shl z, p
        or x, z
        push 1, x               # 16 clocks of one wire from this size nibble on
        sub y, 16
        bge y, DATA, cut
        ld y, [LEFT]
        jmp more
done:   ld z, [NEW]
        st z, [OLD]
        add z, 1
        and z, 15
        st z, [NEW]
        jmp next

clock:  do 1 stream { rise: d1 ; fall: d0 }     # every thread starts on a same clock
        sync

data:   do 16 stream { rise: get }
note:   mov x, io
        ld z, [HERE]
        st p, [my+z]
        mov p, x
        jmp note

# notes stay if naudsync was low in them, just before or just after
audsync:  do 16 stream { rise: get }
        jmp rest
low:    mov q, 3
keep:   add z, 1
        st z, [HERE]
look:   mov x, io
        st p, [my+z]
        mov p, x
        bne x, 0, low
        dec q, keep
rest:   mov q, 1
        and z, 15
        jmp look

build:  pull x, 1
        st x, [SEEN]
        mov x, 0
        mov p, 0
        pull y, 1
        jal q, weave
        pull y, 1
        jal q, weave
        pull y, 1
        and z, y, 1
        shl z, 1
        st z, [SIZE]
        jal q, weave
        pull y, 1
        and z, y, 1
        ld q, [SIZE]
        or z, q
        st z, [SIZE]
        jal q, weave
        ld z, [SIZE]
        ld y, [z+PLACES]
        ld q, [SEEN]
        and q, y
        xor q, y
        bne q, 0, build         # cut short
        ld q, [HALVES+1]
        xor x, q
        ld y, [z+BITS]
        and x, y
        xor x, q
        beq z, 3, whole
        ld p, [HALVES]
whole:  st p, [HALVES]
        st x, [HALVES+1]
        push 0, p
        push 0, x
        jmp build

# adds one wire to both halves in p and x, one bit for each nibble
weave:  shr y, 1
        and z, y, 15
        ld z, [z+SPREAD]
        shl x, 1
        or x, z
        shr y, 4
        and z, y, 15
        ld z, [z+SPREAD]
        shl p, 1
        or p, z
        jr q
