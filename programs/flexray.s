# flexray node with one static slot at 10 mbit/s, txd uo0, txen uo1 low while sending, rxd ui0
# a host loads polynomials for a frame crc 0xd3b6ba and for a header crc 0x50e, both low bit first
# queue 0 takes a frame for each cycle, two bytes a word, header first, with room for a cycle number
# queue 1 gives where words of a frame heard start and how many, 0x100 more if bad, own ones too
# an own frame follows a good sync frame by SLOTS slots
.equ SYNC 1             # slot of a sync frame to follow
.equ SLOT 3000          # clocks in a slot
.equ SLOTS 2
.equ LEAD 165           # from start of a sync frame to its time as read, and through pins
.equ SEED_LOW 0x3b7f    # channel a starts at 0xfedcba, channel b at 0xabcdef, which is 0xf7b3d5 here
.equ SEED_HIGH 0x5d
.equ WHEN 0             # when a frame began
.equ BEGAN 1            # same for a frame under check
.equ SYNCED 2           # and for last good sync frame
.equ CYCLE 3
.equ FROM 4
.equ SIZE 5
.equ BUF 5              # own frame, last word first, up to 119 words behind its header
.equ RING 256           # words of frames heard, without a frame crc

        pin net0, low           # pulse for a good sync frame
        pin net1, low
        spawn falls
        spawn hear
        spawn keep

send:   pull x, 0
        pull y, 0
        shr z, y, 9             # header counts payload in words
        st x, [z+BUF+3]
        st y, [z+BUF+2]
        add z, 1
        st z, [SIZE]
fill:   pull x, 0
        st x, [z+BUF]
        dec z, fill
        wire ck=net0
        do 1 { now: }
        do 1 { rise: }
        ld y, [CYCLE]
        ld z, [SIZE]
        ld x, [z+BUF]
        or x, y
        st x, [z+BUF]
        mov x, t
        ld p, [SYNCED]
        sub p, x
        add p, SLOT-LEAD
        mov x, SLOTS
        jmp count
wait:   do 1 { p: }
        mov p, SLOT
count:  dec x, wait
        wire ck=uo1 out=uo0
        mov io, 1               # 9 low bits and a high one
        do 10 stream { p: put c0 }
        mov p, 6
        mov x, SEED_LOW
        mov y, SEED_HIGH
        add z, 2
word:   ld q, [z+BUF]
        shr q, 8
        or q, 0x200             # high and low before each byte
        mov io, q
        rev q, 8
        crc q, 8, wide
        beq z, 1, sum
        ld q, [z+BUF]
        and q, 255
        or q, 0x200
        mov io, q
        rev q, 8
        crc q, 8, wide
        sub z, 1
        jmp word
sum:    rev q, x, 8
        or q, 0x200
        mov io, q
        shr q, x, 8
        rev q, 8
        or q, 0x200
        mov io, q
        rev q, y, 8
        or q, 0x200
        mov io, q
        do 1 { p: d0 ; p: d1 }
        do 1 { p: c1 }
        jmp send

# net1 flips at each fall in a frame, since rises may come 40 ns off
falls:  wire ck=ui0 out=net1
        mov h, rest
        mov q, 96               # 16 bits without a fall end a frame
rest:   mode
        mov p, 30
        do 1 { high: }
        do 1 { fall: dflip }    # start sequence
        mode limit
        do 1 { rise: }
        do 1 { fall: dflip }    # low bit before first byte
        do 16 stream { fall: dflip }
        mov x, t
        st x, [WHEN]
        sync

# queue 2 gets bytes of a frame, 0x100 more if another one follows, or 0x200 if its coding is broken
hear:   wire in=ui0 ck=ui0
        mode lsb
        mov p, 66
        do 1 { high: }          # 11 bits of rest
        wire in=ui0 ck=net1
        mode sync lsb
        mov p, 600
        mov q, 2
        do 1 { edge: }
        do 10 stream { p: get } # each fall moves next sample to 3 clocks behind it
        mov p, 6
        mov x, io               # a low bit, a byte and a high bit
        bset x, 0, quit         # no fall came
more:   shr x, 1
        push 2, x
        bclr x, 8, quit
        mov x, io
        bclr x, 0, more
        mov x, 0x200
        push 2, x
quit:   idle
        jmp hear

# checks frames and saves each in a ring
keep:   mov z, RING
frame:  blt z, 382, fits        # one of any size
        mov z, RING
fits:   st z, [FROM]
        mov x, SEED_LOW
        mov y, SEED_HIGH
        pull p, 2
        ld q, [WHEN]
        st q, [BEGAN]
        jmp first
even:   pull p, 2
first:  crc p, 8, wide
        rev q, p, 8
        shl q, 8
        bclr p, 8, cut          # never an odd number of bytes
        pull p, 2
        crc p, 8, wide
        bclr p, 8, last
        rev p, 8
        or p, q
        st p, [z]
        add z, 1
        or z, RING
        jmp even
cut:    mov p, 0x200
last:   shr p, 8
        or p, x
        or p, y                 # 0 for a good end and a good crc
        mov y, z
        ld z, [FROM]
        bne p, 0, bad
        ld q, [z]               # header crc skips 3 bits, then covers 20
        rev p, q, 16
        and p, 0xfff8
        mov x, 0x23a
        crc p, 8, slot1
        shr p, 8
        crc p, 8, slot1
        ld p, [z+1]
        rev p, 16
        crc p, 8, slot1
        shr p, 8
        crc p, 8, slot1
        ld p, [z+2]
        rev p, 16
        crc p, 1, slot1
        shr p, 1
        crc p, 1, slot1
        bne x, 0, bad
        and q, 0x17ff
        bne q, 0x1000+SYNC, good
        ld q, [z+2]
        and q, 0x3f00
        st q, [CYCLE]
        ld q, [BEGAN]
        st q, [SYNCED]
        pin net0, high
        pin net0, low
good:   sub q, y, z
        jmp tell
bad:    sub q, y, z
        add q, 0x100
tell:   push 1, z
        push 1, q
        mov z, y
        jmp frame
