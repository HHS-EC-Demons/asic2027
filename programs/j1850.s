# sae j1850 vpw node, hears a bus on ui0 and drives it from uo0, high is active
# queue 0 takes up to 11 bytes of a frame to send, plus 0x100 on a last one, its crc is made here
# queue 1 gives bytes of each frame heard, plus 0x100 on a last one, or only 0x200 for a broken frame
# queue 2 gives 0 for each frame sent, and a frame which loses its turn goes out again
# polynomial slot 1 must hold 0xb8, which is crc 8 for low bit first
.equ US 60              # clocks per us, 15 for 4x speed
.equ UNIT 32*US         # a short pulse is 2 units and a long one 4
.equ LAG 8*US           # from uo0 through a transceiver back to ui0
.equ GOOD 0x23          # left over from a right crc
.equ OWN 0              # 1 while a frame on its way to queue 1 is our own
.word OWN 0

        spawn send
        wire in=ui0 ck=ui0
        mode limit
        mov q, 239*US           # no pulse of a frame lasts longer
idle:   mov h, idle
        do 1 { rise: }
        mov y, t
        do 1 { fall: }
        sub p, t, y
        add y, p
        shr p, 3
        blt p, 163*US/8, idle   # too short for a start of frame
        mov h, over
        mov z, 0
byte:   mov x, 1
bit:    do 1 { edge: get }
        shl x, 1
        or x, io                # a short pulse says its own level, a long one says its inverse
        sub p, t, y
        add y, p
        shr p, 3
        blt p, 34*US/8, broken
        blt p, 96*US/8, short
        bge p, 163*US/8, eod
        xor x, 1
short:  bclr x, 8, bit
        st x, [my+z]
        add z, 1
        blt z, 13, byte
broken: st zero, [OWN]
        mov p, 0x200
        push 1, p
        jmp idle

eod:    shr x, 1                # an answer inside this frame would follow, and is skipped
over:   bne x, 1, broken        # cut inside a byte
        blt z, 2, broken
        mov p, z
        mov z, 0
        mov x, 0xff
check:  ld y, [my+z]
        rev y, y, 8
        crc y, 8, slot1
        add z, 1
        dec p, check
        bne x, GOOD, broken
        ld y, [OWN]
        st zero, [OWN]
        bne y, 0, idle
        sub p, z, 1
        mov z, 0
give:   ld y, [my+z]
        add z, 1
        beq p, 1, last          # each byte still has 0x100 from its count of bits
        and y, 0xff
last:   push 1, y
        dec p, give
        jmp idle

send:   wire in=ui0 ck=ui0 out=uo0
        mode inv_ck limit       # so ck rises when this bus goes quiet
        mov q, UNIT
        do 1 { now: d0 }
take:   mov x, 0xff
        mov z, 0
fill:   pull y, 0
        rev p, y, 8
        crc p, 8, slot1
        and p, y, 0xff
        xor p, 0x55             # now a 1 means a long pulse
        st p, [my+z]
        add z, 1
        bclr y, 8, fill
        rev x, x, 8
        xor x, 0x1aa            # inverted, and marked as last
        st x, [my+z]
wait:   mov p, 268*US
        do 1 { now: }
        do 1 { high: }
        mov h, start
        do 1 { fall: }          # join a start of frame, or make one 32 us later
start:  mov h, lost
        mov p, 200*US
        do 1 { now: d1 }
        do 1 { p: d0 ; rise: }
        mov p, UNIT-LAG
        mov z, 0
next:   ld x, [my+z]
        mov y, 4
pair:   do 1 { p: is0 }         # quiet pulse, counted from when this bus fell
        bclr x, 7, low
        do 2 { q: is0 }         # lost if someone ends sooner
low:    mov h, up
        do 1 { fall: }          # others may be a little early
up:     mov h, lost
        do 1 { now: d1 }
        do 1 { q: is1 }
        bclr x, 6, high
        do 2 { q: is1 }
high:   do 1 { q: d0 ; rise: }  # lost if someone holds on
        shl x, 2
        dec y, pair
        ld x, [my+z]
        add z, 1
        bclr x, 8, next
        mov y, 1
        st y, [OWN]
        push 2, zero
        jmp take
lost:   pin uo0, low
        jmp wait
