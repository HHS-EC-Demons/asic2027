# usb power delivery port on uio0, an outside stage shifts levels of a cc wire, bmc at 300 kbit/s
# queue 0 takes a header, then two words for each object, a header of 0 sends a hard reset
# queue 1 gives messages heard in this same form, each already answered with good crc
# queue 2 gives 0 once a message was answered, 1 if nobody did in 3 tries, 2 when a hard reset was heard
.equ SOURCE 0           # 1 for a source, which also is a host
.equ HALF 100           # clocks in half a bit
.equ NIB 0              # 4 bits for each 5 bit symbol
.equ CODE 32            # symbols for 4 bits
.equ WANT 48            # upper half of a header which waits for its good crc
.equ TRIES 49
.equ BUF 64             # bytes of a message coming in
.word NIB 0 0 0 0 0 0 0 0 0 1 4 5 0 0 6 7 0 0 8 9 2 3 10 11 0 0 12 13 14 15 0 0
.word CODE 0x1e 0x09 0x14 0x15 0x0a 0x0b 0x0e 0x0f 0x12 0x13 0x16 0x17 0x1a 0x1b 0x1c 0x1d
.word WANT 0

        pin net0, low           # pulse for a good crc
        pin net1, low           # high while this chip sends
        pin net2, low           # high while something moves on uio0
        pin net3, low           # high from a message to its answer
        spawn say
        spawn hear
        spawn check

# messages from host
send:   pull x, 0
        bne x, 0, keep
        mov x, 0x200
        push 4, x
        mode
        wire ck=net1
        do 1 { fall: }
        push 2, zero
        jmp send
keep:   st x, [my]
        shr y, x, 8
        st y, [WANT]
        shr y, 3
        and y, 14
        st y, [my+15]           # index of last word
        mov z, 0
        beq y, 0, ready
load:   pull x, 0
        add z, 1
        st x, [my+z]
        dec y, load
ready:  mov y, 3
again:  st y, [TRIES]
        mode inv_ck
        mov p, 1800
        wire ck=net2
        do 1 { now: }
        do 1 { high: }          # 30 us of silence
        wire ck=net3
        do 1 { high: }          # and no answer is due
        mov z, 0
        ld q, [my+15]
bytes:  ld x, [my+z]
        and y, x, 255
        push 4, y
        shr y, x, 8
        sub p, q, z
        beq p, 0, last
        push 4, y
        add z, 1
        jmp bytes
last:   or y, 0x100
        push 4, y
        mode
        wire ck=net1
        do 1 { fall: }
        mode limit
        mov q, 60000
        mov h, quiet
        wire ck=net0
        do 1 { rise: }          # good crc within 1 ms
        push 2, zero
        jmp send
quiet:  ld y, [TRIES]
        dec y, again
        mov x, 1
        push 2, x
        jmp send

# sends bytes from queue 4 behind a preamble, last one has 0x100, 0x200 alone is a hard reset
say:    wire out=uio0
        mode lsb nrzi           # a bit starts with an edge, a 1 has another one inside
        mov p, HALF
        do 1 { now: dz }
rest:   pull q, 4
        pin net1, high
        do 1 { now: }
        mov x, 4
lead:   mov io, 0xaaaa
        do 16 { p: dflip ; p: putn }
        dec x, lead
        bset q, 9, reset
        mov io, 0x6318          # sync-1 3 times, then sync-2
        do 15 { p: dflip ; p: putn }
        mov io, 0x11
        do 5 { p: dflip ; p: putn }
        mov x, 0xffff
        mov y, 0xffff
byte:   crc q, 8, wide
        and z, q, 15
        ld z, [z+CODE]
        mov io, z
        do 5 { p: dflip ; p: putn }
        shr z, q, 4
        and z, 15
        ld z, [z+CODE]
        mov io, z
        do 5 { p: dflip ; p: putn }
        bset q, 10, eop
        bset q, 8, sum
        pull q, 4
        jmp byte
sum:    xor x, 0xffff           # crc follows as 4 more bytes
        xor y, 0xffff
        and z, x, 255
        push 4, z
        shr z, x, 8
        push 4, z
        and z, y, 255
        push 4, z
        shr z, y, 8
        or z, 0x400
        push 4, z
        pull q, 4
        jmp byte
reset:  mov io, 0x1ce7          # rst-1 3 times, then rst-2
        do 15 { p: dflip ; p: putn }
        mov io, 0x19
        jmp tail
eop:    mov io, 0x0d
tail:   do 5 { p: dflip ; p: putn }
        do 1 { p: dflip }       # ends last bit
        do 1 { p: }
        do 3 { p: d0 }          # low before letting go
        do 1 { p: dz }
        pin net1, low
        jmp rest

# turns edges into bytes for queue 5, 0x100 before a message, 0x200 behind
hear:   guard off
        wire ck=net1 out=net2
        mode inv_ck
        mov p, 1
        do 1 { now: d0 }
        do 1 { high: }
        guard net1 high
        wire in=uio0 ck=uio0 out=net2
        mode lsb nrzi
        mov h, hear
        mov p, HALF*3/2
        mov q, HALF*2           # no edge for this long after a bit ends a message
        do 1 { edge: get d1 }
        mov y, io               # a word left there makes next one late
        mode lsb nrzi limit
look:   do 8 { p: ; edge: get } # skips an edge inside a bit, a 0 differs from last level
        mov y, io
        beq y, 0x55, found
        bne y, 0xaa, look
found:  shr y, 7
pair:   do 1 { p: ; edge: get } # preamble ends with two equal bits
        mov x, io
        xor y, x
        beq y, 0, twice
        mov y, x
        jmp pair
twice:  beq x, 0, sop
        do 4 { p: ; edge: get }
        mov y, io
        bne y, 3, hear
        do 15 { p: ; edge: get }
        mov y, io
        xor y, 0x64e7           # rst-1, rst-1, rst-2
        bne y, 0, hear
        mov y, 2
        push 2, y
        jmp hear
sop:    do 3 { p: ; edge: get }
        mov y, io
        bne y, 6, hear
        do 15 { p: ; edge: get }
        mov y, io
        xor y, 0x4718           # sync-1, sync-1, sync-2
        bne y, 0, hear
        mov y, 0x100
        push 5, y
        mov h, over
two:    do 10 { p: ; edge: get }
        mov y, io
        and z, y, 31
        ld x, [z+NIB]
        shr z, y, 5
        ld y, [z+NIB]
        shl y, 4
        or x, y
        push 5, x
        jmp two
over:   mov y, 0x200
        push 5, y
        jmp hear

# checks and answers a message, then gives its words to a host
check:  wire ck=net1
new:    mov x, 0xffff
        mov y, 0xffff
        mov z, 0
more:   pull p, 5
        bset p, 8, new
        bset p, 9, whole
        st p, [z+BUF]
        crc p, 8, wide
        add z, 1
        and z, 63
        jmp more
whole:  xor x, 0x20e3           # what a good crc leaves
        xor y, 0xdebb
        or x, y
        bne x, 0, new
        sub q, z, 4
        ld x, [BUF]
        ld y, [BUF+1]
        and p, x, 31
        bne p, 1, answer
        bge y, 16, answer
        ld p, [WANT]            # a good crc, for which number
        xor p, y
        and p, 14
        bne p, 0, new
        pin net0, high
        pin net0, low
        jmp new
answer: pin net3, high
        and x, 0xc0             # good crc with same revision and number
        or x, 1+SOURCE*32
        and y, 14
        or y, 0x100+SOURCE
        mov p, 1500             # 25 us between messages
        do 1 { now: ; p: }
        push 4, x
        push 4, y
        do 1 { fall: }
        pin net3, low
        mov z, 0
word:   ld x, [z+BUF]
        ld y, [z+BUF+1]
        shl y, 8
        or x, y
        push 1, x
        add z, 2
        sub y, q, z
        bne y, 0, word
        jmp new
