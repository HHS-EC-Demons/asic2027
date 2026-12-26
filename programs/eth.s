# 10base-t ethernet at 10 mbit/s, start any of these
#   send    td+ uo0, td- uo1, queue 0 takes a length in bytes for a frame at word 0, two bytes per word
#   hear    rd ui0, queue 1 gives where a good frame starts and its length, both without crc
# sender adds preamble, padding, crc 32 and link pulses
# frames heard fill a ring of words 256 to 511
.equ SENDING 200        # not 0 while a frame goes out
.equ SPAN 201           # clocks from a start mark to end of its last bit
.equ LOST 202           # frames with a bad crc or a bad size
.equ LEAD 40            # clocks from a start mark to first bit
.equ PULSES 16          # ms between link pulses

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
