# flexray node with one static slot at 10 mbit/s, txd uo0, txen uo1 low while sending, rxd ui0
# a host loads polynomials for a frame crc 0xd3b6ba and for a header crc 0x50e, both low bit first
# queue 0 takes a frame for each cycle, two bytes a word, header first, with room for a cycle number
# queue 1 gives where words of a frame heard start and how many, 0x100 more if bad, own ones too
# an own frame follows a good sync frame by SLOTS slots
.equ SYNC 1             # slot of that sync frame
.equ SLOT 3000          # clocks in a slot
.equ SLOTS 2
.equ LEAD 83            # from start of a sync frame to its time as read, and through pins
.equ SEED_LOW 0x3b7f    # channel a starts at 0xfedcba, channel b at 0xabcdef, which is 0xf7b3d5 here
.equ SEED_HIGH 0x5d
.equ WHEN 0             # when a frame began
.equ SYNCED 1           # same of last good sync frame
.equ CYCLE 2
.equ FROM 3
.equ SIZE 4
.equ BUF 4              # own frame, last word first, up to 120 words behind its header
.equ RING 256           # words of frames heard, without a frame crc

        pin net0, low           # pulse for a good sync frame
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

# queue 2 gets a time, then a byte with next two bits above, 1 if another byte follows, 2 at an end
hear:   wire in=ui0 ck=ui0
wait11: mode
        mov h, wait11
        mov p, 66
        do 1 { high: }          # 11 bits of rest
        mode sync lsb           # each edge moves next sample to a third of its bit
        mov p, 6
        mov q, 2
        do 1 { rise: ; q: is1 }
        do 1 { p: is1 ; p: is0 }
        do 10 stream { p: get }
        mov x, 0                # t would be one bit less so soon
        mov x, t
        push 2, x
byte:   mov x, io
        push 2, x
        shr x, 8
        beq x, 1, byte
        idle
        bne x, 3, wait11
        push 2, zero
        jmp wait11

# checks frames and puts them in a ring
keep:   mov z, RING
frame:  blt z, 383, fits        # one of any size
        mov z, RING
fits:   st z, [FROM]
        pull p, 2
        st p, [WHEN]
        mov x, SEED_LOW
        mov y, SEED_HIGH
even:   pull p, 2
        crc p, 8, wide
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
cut:    mov p, 0
last:   shr p, 8
        xor p, 2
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
        ld q, [WHEN]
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
