# 10base-t ethernet at 10 mbit/s, start any of these
#   send    td+ uo0, td- uo1, queue 0 takes a length in bytes for a frame at word 0, two bytes per word
#   hear    rd ui0, queue 1 gives where a good frame starts and its length, both without crc
#   answer  both of these, and replies to arp and ping up to 254 bytes
# sender adds preamble, padding, crc 32 and link pulses
# frames heard fill a ring of words 256 to 511
.equ SENDING 200        # not 0 while a frame goes out
.equ SPAN 201           # clocks from a start mark to end of its last bit
.equ LOST 202           # frames with a bad crc or a bad size
.equ REPLIES 203
.equ MAC 204            # own address, low byte of each word first
.equ IP 207
.equ LEAD 40            # clocks from a start mark to first bit
.equ PULSES 16          # ms between link pulses
.word REPLIES 0
.word MAC 0x0002 0x0000 0x0100          # 02:00:00:00:00:01
.word IP 0x000a 0x0200                  # 10.0.0.2

send:   wire ck=uo1 out=uo0
        mode lsb diff
        st zero, [SENDING]
        do 1 { now: d0 c0 }
        spawn line
        spawn link
next:   pull x, 0
        blt x, 60, pad
frame:  mov y, x                # 48 clocks per byte, 12 more bytes than given
        add y, 12
        shl z, y, 5
        shl y, 4
        add y, z
        add y, LEAD
        st y, [SPAN]
        mov z, 0
pair:   ld y, [z]
        add z, 1
        and p, y, 255
        dec x, high
        or p, 0x100             # marks a last byte
        push 2, p
        jmp next
high:   push 2, p
        shr y, 8
        dec x, low
        or y, 0x100
        push 2, y
        jmp next
low:    push 2, y
        jmp pair

pad:    shr z, x, 1
        bclr x, 0, clear        # an odd byte shares its word
        ld y, [z]
        and y, 255
        st y, [z]
        add z, 1
clear:  bge z, 30, full
        st zero, [z]
        add z, 1
        jmp clear
full:   mov x, 60
        jmp frame

line:   pull q, 2
        mov x, 0xffff
        mov y, 0xffff
        st x, [SENDING]
        do 1 { now: }           # start mark
        spawn tail
        mov p, LEAD
        mov io, 0x55
        do 8 stream { p: putn ; p: put }
        mov p, 3
        mov io, 0x55
        mov io, 0x55
        mov io, 0x55
        mov io, 0x55
        mov io, 0x55
        mov io, 0x55
        mov io, 0xd5
byte:   mov io, q
        crc q, 8, wide
        bset q, 8, last
        pull q, 2
        jmp byte
last:   xor x, 0xffff
        xor y, 0xffff
        mov io, x
        shr x, 8
        mov io, x
        mov io, y
        shr y, 8
        mov io, y
        sync
        st zero, [SENDING]
        mov p, 576              # 9.6 us between frames
        do 1 { p: }
        mov p, 3
        jmp line

tail:   ld p, [SPAN]            # line must end high for 300 ns, then rest
        do 1 { p: d1 }
        mov p, 18
        do 1 { p: d0 c0 }
        halt

link:   do 1 { now: }
        mov p, 60000
        mov q, 6
wait:   mov x, PULSES
ms:     do 1 { p: }
        dec x, ms
        ld x, [SENDING]
        bne x, 0, wait
        do 1 { now: d1 }
        do 1 { q: d0 c0 }
        jmp wait

hear:   spawn keep
        wire in=ui0 ck=ui0
        mov p, 4                # from one bit into next, past an edge between bits
        mov q, 6                # no edge for this long ends a frame
listen: mov h, listen
        mode
        do 1 { now: }
        do 1 { rise: }
        mode lsb limit inv_in   # first half of a bit is its inverse
        do 8 now { p: ; edge: get }     # preamble has no edges between bits
        mov y, io
        fork 8                  # one copy per place a byte may start
        shl p, x, 1
        shl y, x, 2
        add p, y
        add p, 76
        do 8 stream { p: ; edge: get }
        mov p, 4
hunt:   mov y, io
        beq y, 0xd5, start
        claim y == 0x55
        jmp hunt
start:  cut
        mov h, over
        mov x, 0xffff
        mov y, 0xffff
heard:  mov z, io
        crc z, 8, wide
        push 3, z
        jmp heard
over:   xor x, 0x20e3           # what a good crc leaves
        xor y, 0xdebb
        or x, y
        mov z, 0x100
        beq x, 0, good
        mov z, 0x200
good:   push 3, z
        jmp listen

keep:   st zero, [LOST]
        mov z, 256
fresh:  mov y, 0                # bytes so far
        mov q, z                # where this frame starts
even:   pull x, 3
        bge x, 0x100, done
        add y, 1
        st x, [z]
        pull p, 3
        bge p, 0x100, odd
        add y, 1
        shl p, 8
        or x, p
        st x, [z]
        add z, 1
        and z, 255
        or z, 256
        jmp even
odd:    mov x, p
        add z, 1
        and z, 255
        or z, 256
done:   bne x, 0x100, bad
        blt y, 64, bad
        bge y, 513, bad
        sub y, 4
        push 1, q
        push 1, y
        jmp fresh
bad:    ld x, [LOST]
        add x, 1
        st x, [LOST]
        mov z, q
        jmp fresh

answer: spawn send
        spawn hear
take:   pull q, 1
        pull p, 1
        bge p, 255, take
        mov y, 0
copy:   mov z, q
        ld x, [z]
        mov z, y
        st x, [z]
        add q, 1
        and q, 255
        or q, 256
        add y, 1
        shl x, y, 1
        sub x, p
        bset x, 15, copy
        ld x, [6]
        beq x, 0x0608, arp
        bne x, 0x0008, take
        ld x, [7]
        and x, 255
        bne x, 0x45, take       # ip 4 without options
        ld x, [10]
        and x, 0xff3f
        bne x, 0, take          # a fragment
        ld x, [11]
        shr x, 8
        bne x, 1, take          # icmp
        ld x, [17]
        bne x, 8, take          # echo request
        mov z, 0
mine:   ld x, [z]               # only to this station
        ld y, [z+MAC]
        xor x, y
        bne x, 0, take
        add z, 1
        blt z, 3, mine
        mov z, 15
        jal q, for_us
        ld x, [13]
        st x, [15]
        ld x, [14]
        st x, [16]
        ld x, [IP]
        st x, [13]
        ld x, [IP+1]
        st x, [14]
        st zero, [17]           # reply
        ld x, [18]
        add x, 8                # checksum makes up for it
        bge x, 8, around
        add x, 1
around: st x, [18]
        jmp reply

arp:    ld x, [10]
        bne x, 0x0100, take     # who has
        mov z, 19
        jal q, for_us
        mov z, 0
turn:   ld x, [z+11]            # sender becomes target
        st x, [z+16]
        add z, 1
        blt z, 5, turn
        mov z, 0
own:    ld x, [z+MAC]           # and both addresses follow each other here
        st x, [z+11]
        add z, 1
        blt z, 5, own
        mov x, 0x0200
        st x, [10]

reply:  mov z, 0
back:   ld x, [z+3]
        st x, [z]
        ld x, [z+MAC]
        st x, [z+3]
        add z, 1
        blt z, 3, back
        push 0, p
        mov q, 300
begun:  do 1 { now: }           # buffer is busy until this frame is out
        do 1 { q: }
        ld x, [SENDING]
        beq x, 0, begun
gone:   do 1 { now: }
        do 1 { q: }
        ld x, [SENDING]
        bne x, 0, gone
        ld x, [REPLIES]
        add x, 1
        st x, [REPLIES]
        jmp take

for_us: ld x, [z]               # return only if words at z hold own ip
        ld y, [IP]
        xor x, y
        bne x, 0, take
        ld x, [z+1]
        ld y, [IP+1]
        xor x, y
        bne x, 0, take
        jr q
