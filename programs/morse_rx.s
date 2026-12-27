# morse receiver on ui0, high while a key is down, follows speed of its sender
# queue 1 gives ascii codes, 32 after a word, or 0x8000 plus a code which is no letter
.equ TICK 60000         # 1 ms
.equ UNIT 60            # ticks in a dot at first, 0.75 to 1.7 times this will do
.equ CODES 0            # from ascii 32 on, first signal in low bit, 1 for a dash, then a 1 above
.word CODES+0 0x01 0 0x52 0 0 0 0 0x5e 0x2d 0x6d 0 0x2a 0x73 0x61 0x6a 0x29
.word CODES+16 0x3f 0x3e 0x3c 0x38 0x30 0x20 0x21 0x23 0x27 0x2f 0x47 0 0 0x31 0 0x4c
.word CODES+32 0x56 0x06 0x11 0x15 0x09 0x02 0x14 0x0b 0x10 0x04 0x1e 0x0d 0x12 0x07 0x05 0x0f
.word CODES+48 0x16 0x1b 0x0a 0x08 0x03 0x0c 0x18 0x0e 0x19 0x1d 0x13 0 0 0 0 0

        spawn names
        wire in=ui0
        mov p, TICK
        mov q, 2*UNIT           # anything longer is a dash
        mov z, 0                # code so far
        mov y, 1                # place of next signal in it
        do 1 { now: }
quiet:  do 1 { p: get }
        beq io, 0, quiet
down:   mov x, 0
key:    add x, 1
        do 1 { p: get }
        beq io, 1, key
        sub x, q
        bset x, 15, dot
        or z, y
        add x, q                # a dash is 3 dots, so take 5/8 of it
        shr p, x, 2
        add x, p
        shr x, 1
        jmp learn
dot:    add x, q
        shl x, 1
learn:  add q, x                # q follows twice a dot
        shr q, 1
        shl y, 1
        mov p, TICK
        mov x, q
up:     do 1 { p: get }
        beq io, 1, down
        dec x, up
        or z, y
        push 2, z
        mov z, 0
        mov y, 1
        shr x, q, 1
        add x, q
pause:  do 1 { p: get }
        beq io, 1, down
        dec x, pause
        mov x, 1                # 5 dots of silence end a word
        push 2, x
        jmp quiet

# finds a letter for each code
names:  pull y, 2
        mov z, 64
find:   ld x, [z+CODES-1]
        sub x, y
        beq x, 0, found
        dec z, find
        or y, 0x8000
        push 1, y
        jmp names
found:  add z, 31
        push 1, z
        jmp names
