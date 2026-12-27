# lfast at 5 mbit/s, its slow mode, data out uo0 with its inverse on uo1, data in ui0, both rest low
# queue 0 takes frames to send, queue 1 gives frames heard, each a header, then two bytes a word, first one high
# a header holds size in bits 7 to 5, channel in bits 4 to 1 and clear to send in bit 0
.equ BIT 12
.equ SIZES 0            # bytes behind a header
.word SIZES 1 4 8 12 16 32 64 36

        spawn hear
        wire ck=uo1 out=uo0
        mode diff
        mov p, BIT
        do 1 { now: d0 }
send:   pull x, 0
        pull y, 0
        shr z, x, 5
        ld q, [z+SIZES]
        mov io, 0xa8            # sync pattern
        do 8 now stream { p: put }
        mov io, 0x4b
        mov io, x
pair:   shr z, y, 8
        mov io, z
        dec q, low
        jmp end
low:    mov io, y
        dec q, more
end:    sync
        do 2 { p: d0 }          # no request to sleep, then a rest
        jmp send
more:   pull y, 0
        jmp pair

hear:   wire in=ui0 ck=ui0
        mode sync               # every edge moves next bit to its middle
        mov p, BIT
        mov q, BIT/2
        mov h, first
first:  do 1 { rise: ; q: is1 }
        do 7 { p: get }
        do 8 stream { p: get }
        mov x, io
        bne x, 0x28, stop
        mov x, io
        bne x, 0x4b, stop
        mov x, io
        push 1, x
        shr z, x, 5
        ld z, [z+SIZES]
two:    mov x, io
        shl x, 8
        dec z, second
        jmp last
second: mov y, io
        or x, y
        dec z, next
last:   push 1, x
stop:   idle
        jmp first
next:   push 1, x
        jmp two
