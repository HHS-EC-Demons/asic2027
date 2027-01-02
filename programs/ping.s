# small 10base-t station at 10 mbit/s, answers arp and ping, td+ uo0, td- uo1, rd ui0
# one thread hears a frame, turns this frame around and sends an answer, so a frame which comes meanwhile is lost
# an answer waits for 9.6 us of silence, and a link pulse goes out every 16 ms
# each data word holds one byte, and MAC and IP may change at any time
.equ MAC 0              # own address, 6 words
.equ IP MAC+6           # 4 words
.equ ANSWERS 10
.equ SIZE 11            # bytes of a frame at work with its crc, or 0
.equ BUF 16             # start of a frame, 8 bytes which each frame begins with
.equ TOP 256            # first word behind, so frames up to TOP-BUF-9 bytes with crc get an answer
.equ FRAME BUF+8
.equ LEAD 200           # clocks from a start mark to first bit
.equ PULSES 16          # ms between link pulses
.word MAC 2 0 0 0 0 1   # 02:00:00:00:00:01
.word IP 10 0 0 2
.word ANSWERS 0
.word BUF 0x55 0x55 0x55 0x55 0x55 0x55 0x55 0xd5

        wire ck=uo1 out=uo0
        mode diff
        do 1 { now: d0 c0 }
        st zero, [SIZE]
        spawn link

listen: idle
        mov h, ready
        jmp rest
ready:  st zero, [SIZE]
        mov h, listen
        mode
        do 1 { rise: }          # a frame or a link pulse
        mode lsb limit inv_in   # first half of a bit is its inverse
        mov p, 76               # twelve bits go by while this thread gets ready
        mov q, 6                # no edge for this long ends a frame
        do 1 { p: ; edge: get } # a link pulse is over by now
        mov h, begin
        do 16 stream { p: ; edge: get isflip }  # bits of a preamble take turns, and twelve more go by
        mov p, 4                # from one bit into next, past an edge between bits
turns:  mov y, io
        jmp turns
begin:  mov h, over             # two equal bits end it, and time counts from here on
        mov p, 100              # two bytes go by while this thread gets ready
        do 8 stream { p: ; edge: get }
        mov p, 4
        mov z, FRAME+2
byte:   st io, [z]
        add z, 1
        blt z, TOP, byte
        jmp listen              # too long

over:   sub p, z, FRAME
        blt p, 64, listen       # a piece of a frame
        st p, [SIZE]
        ld x, [MAC]             # both bytes are own ones or all ones, or else its crc is wrong
        ld y, [MAC+1]
        ld q, [FRAME+2]
        bne q, 255, mine
        mov x, q
        mov y, q
mine:   st x, [FRAME]
        st y, [FRAME+1]
        mov h, whole
        jmp sum
whole:  xor x, 0x20e3           # what a good crc leaves
        xor y, 0xdebb
        or x, y
        bne x, 0, listen
        ld x, [FRAME+12]
        bne x, 8, listen
        ld x, [FRAME+13]
        beq x, 6, arp
        bne x, 0, listen
        ld x, [FRAME+14]
        bne x, 0x45, listen     # ip 4 without options
        ld x, [FRAME+20]
        and x, 0x3f
        ld y, [FRAME+21]
        or x, y
        bne x, 0, listen        # a fragment
        ld x, [FRAME+23]
        bne x, 1, listen        # icmp
        ld x, [FRAME+34]
        bne x, 8, listen        # echo request
        mov z, 0
to_us:  ld x, [z+FRAME]
        ld y, [z+MAC]
        xor x, y
        bne x, 0, listen
        add z, 1
        blt z, 6, to_us
        mov z, 0
swap:   ld x, [z+FRAME+26]
        ld y, [z+FRAME+30]
        st x, [z+FRAME+30]
        st y, [z+FRAME+26]
        ld x, [z+IP]
        xor x, y
        bne x, 0, listen
        add z, 1
        blt z, 4, swap
        st zero, [FRAME+34]     # reply
        ld x, [FRAME+37]
        shl x, 8
        ld y, [FRAME+36]
        or x, y
        add x, 8                # checksum makes up for it
        bge x, 8, around
        add x, 1
around: st x, [FRAME+36]
        shr x, 8
        st x, [FRAME+37]
        jmp reply

arp:    ld x, [FRAME+21]
        bne x, 1, listen        # who has
        mov z, 6
who:    ld x, [z+FRAME+32]
        ld y, [z+MAC]
        xor x, y
        bne x, 0, listen
        add z, 1
        blt z, 10, who
        mov z, 0
turn:   ld x, [z+FRAME+22]      # sender becomes target
        st x, [z+FRAME+32]
        ld x, [z+MAC]           # and both own addresses follow each other
        st x, [z+FRAME+22]
        add z, 1
        blt z, 10, turn
        mov x, 2
        st x, [FRAME+21]

reply:  mov z, 0
back:   ld x, [z+FRAME+6]
        st x, [z+FRAME]
        ld x, [z+MAC]
        st x, [z+FRAME+6]
        add z, 1
        blt z, 6, back
        ld p, [SIZE]
        sub p, 4
        mov h, sealed
        jmp sum
sealed: xor x, 0xffff
        xor y, 0xffff
        st x, [z]               # right behind its last byte
        shr x, 8
        st x, [z+1]
        st y, [z+2]
        shr y, 8
        st y, [z+3]
        mov h, free
        jmp rest
free:   wire ck=uo1 out=uo0
        mode lsb diff
        ld x, [SIZE]
        add x, 7                # bytes behind a first one
        shl p, x, 5
        shl y, x, 4
        add p, y                # 48 clocks each
        add p, LEAD+48
        mov q, 18
        mov z, BUF
        do 1 { now: }           # start mark
        spawn tail
        mov p, LEAD
        ld io, [z]
        do 8 stream { p: putn ; p: put }
        mov p, 3
send:   add z, 1
        ld io, [z]
        dec x, send
        sync
        ld x, [ANSWERS]
        add x, 1
        st x, [ANSWERS]
        jmp listen

tail:   do 1 { p: d1 ; q: d0 c0 }       # line must end high for 300 ns, then rest
        halt

rest:   wire in=ui0 ck=ui0      # goes on at h once nobody has sent for 6.4 us
        mode limit
        mov q, 384
        do 1 { now: }
edges:  do 1 { edge: }
        jmp edges

sum:    mov x, 0xffff           # crc 32 of p bytes, then on at h
        mov y, 0xffff
        mov z, FRAME
next:   ld q, [z]
        crc q, 8, wide
        add z, 1
        dec p, next
        fail

link:   mov p, 60000
        mov q, 6
pulse:  do 1 { now: d1 ; q: d0 c0 }
        mov x, PULSES
ms:     do 1 { p: }
        dec x, ms
        mov x, 1                # one more while a frame is at work
        ld y, [SIZE]
        bne y, 0, ms
        jmp pulse
