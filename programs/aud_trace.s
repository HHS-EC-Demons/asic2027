# superh aud branch trace port, audck uo0, naudsync uo1, audata0 to audata3 on uo2 to uo5
# queue 0 takes a branch address, high half first
# sends 1, 2, 4 or 8 nibbles, low one first, enough to reach last nibble which differs from address before
.equ HIGH 3             # clocks of audck, 10 MHz
.equ LOW 3
.equ TICK HIGH+LOW
.equ LEAD 240/TICK*TICK+HIGH-1          # time to get bits ready, and data moves as audck falls
.equ HALVES 0           # last address, high half first
.equ SIZE 2             # 8 more than power of 2 for how many nibbles
.equ TAKE 3             # ones for a size nibble and each nibble after it
.equ SIZES 4
.word HALVES 0 0 8 3 3 7 0x1f 0x1ff

        mode lsb
        wire ck=uo0 out=net0
        mov p, LOW
        mov q, HIGH
        spawn clock
        mov z, 0
more:   spawn data
        add z, 1
        bne z, 4, more
        wire out=net1
        do 1 { now: d0 }
next:   pull p, 0
        pull y, 0
        mov z, 3
        ld x, [HALVES]
        xor x, p
        bne x, 0, size
        mov z, 2
        ld x, [HALVES+1]
        xor x, y
        bge x, 0x100, size
        mov z, 1
        bge x, 0x10, size
        mov z, 0
size:   st p, [HALVES]
        st y, [HALVES+1]
        ld y, [z+SIZES]
        st y, [TAKE]
        or z, 8
        st z, [SIZE]
        wire ck=net0 out=net1
        do 1 { rise: d1 }       # everything counts from here
        wire out=uo1
        xor y, 0x3ff
        or io, y, 1             # low for each nibble after size
        mov p, LEAD
        do 10 stream { p: put }
        mov p, TICK
        sync
        pin net1, low
        jmp next

clock:  do 1 stream now { p: c1 d1 ; q: c0 d0 }
        sync

# data wire number z, idle nibble is 0011
data:   shl x, z, 10
        add pins, x, 31 | 17 << 5 | 10 << 10    # ck net1, out uo2 and up
        mov x, 3
        shr io, x, z
        do 1 { now: put }
wire:   mov p, LEAD-1
        do 1 { rise: }
        ld x, [HALVES]
        jal q, pick
        shl x, 4
        st x, [my]
        ld x, [HALVES+1]
        jal q, pick
        ld y, [my]
        or x, y
        shl x, 1
        ld y, [SIZE]
        shr y, z
        and y, 1
        or x, y
        ld y, [TAKE]
        and x, y
        bge z, 2, send
        xor y, 0x3ff
        or x, y
send:   mov io, x
        do 10 stream { p: put }
        mov p, TICK
        sync
        jmp wire

# bit z of each nibble in x, next to each other
pick:   shr x, z
        and x, 0x1111
        shr y, x, 3
        or x, y
        and x, 0x0303
        shr y, x, 6
        or x, y
        and x, 15
        jr q
