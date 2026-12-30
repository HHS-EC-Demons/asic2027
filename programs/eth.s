# 10base-t ethernet at 10 mbit/s, start any of these
#   send    td+ uo0, td- uo1, queue 0 takes a length in bytes for a frame at word 0, two bytes per word
#   hear    rd ui0, queue 1 gives where a good frame starts and its length, both without crc
#   answer  both of these, and replies to arp and ping up to 254 bytes
# sender adds preamble, padding, crc 32 and link pulses
# hear pulls net0 low while another station sends. then send holds a frame back,
# and a frame which already goes out has crashed, so send ends its preamble, jams, rests
# and tries again, up to 16 times
# frames heard fill a ring of words 256 to 511
# words from 200 on lie in queues 4 and 5, which stay unused, and queue 7 tells send how a frame ended
.equ SENDING 200        # not 0 while a frame waits or goes out
.equ SPAN 201           # clocks from a start mark to 15 bits before its last one ends
.equ LOST 202           # frames with a bad crc or a bad size
.equ REPLIES 203
.equ MAC 204            # own address, low byte of each word first
.equ IP 207
.equ CRASHES 209        # frames cut short because another station sent too
.equ DROPPED 210        # frames given up after 16 crashes
.equ FULL 211           # 1 if this link carries both ways at once
.equ SLOT 3072          # 51.2 us, rests after a crash are a random number of these
.equ BUSY 80            # a guard which fails while net0 is low
.equ LEAD 100           # clocks from a start mark to first bit
.equ HEAD 484           # and to end of preamble and start byte
.equ PULSES 16          # ms between link pulses
.word REPLIES 0
.word MAC 0x0002 0x0000 0x0100          # 02:00:00:00:00:01
.word IP 0x000a 0x0200                  # 10.0.0.2
.word CRASHES 0
.word DROPPED 0
.word FULL 0

send:   wire ck=uo1 out=uo0
        mode lsb diff
        st zero, [SENDING]
        do 1 { now: d0 c0 }
        pin net1, high          # tail pulls this low for a crash
        spawn line
        spawn link
next:   pull q, 0
again:  mov x, q
        blt x, 60, pad
frame:  mov y, x                # 48 clocks per byte, 12 more bytes than given
        add y, 12
        shl z, y, 5
        shl y, 4
        add y, z
        add y, 10               # LEAD without these 15 bits
        st y, [SPAN]
        mov z, 0
pair:   ld y, [z]
        add z, 1
        and p, y, 255
        dec x, high
        or p, 0x100             # marks a last byte
        push 2, p
        jmp sent
high:   push 2, p
        shr y, 8
        dec x, low
        or y, 0x100
        push 2, y
sent:   pull x, 7               # 0 after a crash
        beq x, 0, again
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

line:   mov z, 0                # crashes of this frame
more:   pull q, 2
        mov x, 1
        st x, [SENDING]
        mov x, BUSY
        ld y, [FULL]
        beq y, 0, calm
        mov x, 0
calm:   guard off               # another frame starts this rest again
        mov h, calm
        mov p, 24
        do 1 { now: ; p: }
        mov guard, x
        mov p, 384
        do 1 { p: }
        guard off               # 6.4 us of rest, and 3.2 us more in any case
        mov p, 92
        do 1 { p: }
        mov h, crash
        do 1 { now: }           # start mark
        mov guard, x
        spawn tail
        guard net1 low
        mov p, LEAD
        mov io, 0x55
        do 8 stream { p: putn ; p: put }
        mov p, 3
        mov x, 0xffff
        mov y, 0xffff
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
        guard off
        mov p, 60
        do 1 { p: }
ready:  st zero, [SENDING]
        push 7, p               # p is never 0 here
        jmp line

crash:  idle                    # nothing of this frame is left in io
        mov io, 0x55            # 32 bits, so each station notices
        do 8 stream now { p: putn ; p: put }
        mov io, 0x55
        mov io, 0x55
        mov io, 0x55
        sync
        mov p, 18
        do 1 { now: d1 ; p: d0 c0 }
rest:   bset q, 8, tries        # send still pushes this frame
        pull q, 2
        jmp rest
tries:  ld x, [CRASHES]
        add x, 1
        st x, [CRASHES]
        add z, 1
        beq z, 16, drop
        mov y, z                # up to 1, 3, 7 and at most 1,023 slots
        blt y, 10, slots
        mov y, 10
slots:  mov x, 1
        shl x, y
        sub x, 1
        ld y, [MAC+2]           # differs in two stations with one clock
        shr y, 8
        xor y, now, y
        and x, y
        mov p, SLOT
        do 1 { now: }
        beq x, 0, free
slot:   do 1 { p: }
        dec x, slot
free:   push 7, zero
        jmp more
drop:   ld x, [DROPPED]
        add x, 1
        st x, [DROPPED]
        jmp ready

tail:   mov h, clash
        mov x, t
        ld p, [SPAN]
        do 1 { p: }
        guard off
        mov p, 90
        mov q, 18
        do 1 { p: d1 ; q: d0 c0 }       # line must end high for 300 ns, then rest
        halt
clash:  guard off
        sub x, t, x             # clocks from our start mark to this crash
        bge x, HEAD, told
        mov p, HEAD+100         # preamble and start byte go out first
        sub p, x
        do 1 { p: }
told:   pin net1, low
        pin net1, high
        halt

link:   mov p, 60000
        mov q, 6
pulse:  do 1 { now: d1 }
        do 1 { q: d0 c0 }
wait:   mov x, PULSES
ms:     do 1 { p: }
        dec x, ms
        ld x, [SENDING]
        bne x, 0, wait
        jmp pulse

hear:   spawn keep
        wire in=ui0 ck=ui0
listen: idle                    # a copy with a wrong guess still hears
        mov h, quiet
        mode limit
        mov q, 18
        do 2 now { rise: }      # edges go on, so a station still sends
        pin net0, low
        mov q, 6
        mov h, listen
        jmp bits
quiet:  pin net0, high          # no rise for 300 ns
        mov h, listen
        mode
        mov p, 4                # from one bit into next, past an edge between bits
        mov q, 6                # no edge for this long ends a frame
        do 1 { now: }
        do 1 { rise: }
bits:   mode lsb limit inv_in   # first half of a bit is its inverse
        do 8 now { p: ; edge: get }     # preamble has no edges between bits
        mov y, io
        pin net0, low           # 8 bits, so more than a link pulse
        fork 8                  # one copy per place a byte may start
        shl p, x, 1
        shl y, x, 2
        add p, y
        add p, 136              # time for all copies to get here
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
