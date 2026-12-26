# dmx512 sender on uo0, 250 kbaud 8n2
# queue 0 takes a start code plus 0x100, then up to 512 slots
.equ BIT 240
.equ BREAK 10560        # 176 us
.equ MAB 960            # 16 us of mark after break

        wire out=uo0
        mode lsb
        mov p, BIT-1
        do 1 { now: d1 }
loop:   pull x, 0
        bclr x, 8, slot
        mov q, BREAK
        do 1 { now: d0 }
        do 1 { q: d1 }
        mov q, MAB
        do 1 { q: }
slot:   and x, 0xff
        shl x, 1
        or x, 0x600             # two stop bits
        mov io, x
        do 11 { now: put ; p: }
        jmp loop
