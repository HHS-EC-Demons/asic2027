# irda sir, a pulse of 3/16 bit for each 0 and none for a 1, 8n1 bytes
# led drive uo0 from queue 0, detector ui0 low during light, bytes heard to queue 1
.equ BIT 521
.equ PULSE BIT*3/16
.equ LEAST 50           # clocks of light that count as a pulse, shorter ones are noise

        do 1 { now: d0 }
        spawn widen
        spawn hear
        wire out=uo0
        mode lsb
        mov p, BIT-PULSE
        mov q, PULSE
        do 1 { now: d0 }
send:   pull x, 0
        shl x, 1
        or x, 0x200             # start bit below, stop bit above
        mov io, x
        do 10 now { p: putn ; q: d0 }
        do 1 { p: }
        jmp send

widen:  wire ck=ui0 out=net0    # one thread turns each pulse into a low level on net0
        mode inv_ck
        mov p, LEAST
        mov q, BIT*4/5
        do 1 { now: d1 }
        do 1 stream { high: d0 ; q: d1 }
        sync                    # never ends

hear:   wire in=net0 ck=net0
        mode lsb
        mov p, BIT
        mov q, BIT*2/5          # middle of that low level
        mov h, drop
next:   do 1 { fall: ; q: is0 }
        do 8 { p: get }
        do 1 { p: is1 }
        mov x, io
        push 1, x
        jmp next
drop:   idle
        jmp next
