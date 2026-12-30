# dmx512 receiver on ui0, keeps COUNT slots from slot FIRST in data words from SLOTS
# word 126 is how many slots last packet had, word 127 counts packets, and irq rises after each
# packets with a start code other than 0 are left alone
.equ BIT 240
.equ BREAK 5160         # 86 us, a break is at least 88
.equ SLOTS 0
.equ FIRST 1
.equ COUNT 16

        wire in=ui0 ck=ui0
        mode lsb
        mov z, 0
        st z, [127]
hunt:   mov y, 0                # bytes seen in this packet
        guard off
        idle
        do 1 { fall: }
        mov p, BREAK
low:    mov h, hunt
        guard ui0 high
        do 1 { p: }
        guard off
        beq y, 0, fresh         # a good packet ends here
        sub y, 1
        st y, [126]
        ld x, [127]
        add x, 1
        st x, [127]
        irq
fresh:  mov y, 0
        do 1 { rise: }
        mov p, BIT
        mov q, BIT/2
next:   mov h, next
        do 1 { fall: ; q: is0 }
        mov h, odd
        do 8 { p: get }
        do 2 { p: is1 }
        mov x, io
        bne y, 0, data
        bne x, 0, hunt
data:   sub z, y, FIRST
        add y, 1
        bge z, COUNT, next
        st x, [z+SLOTS]
        jmp next
odd:    mov x, io
        bne x, 0, hunt
        mov p, BREAK-BIT*19/2   # zeros without a stop bit may start a break
        jmp low
