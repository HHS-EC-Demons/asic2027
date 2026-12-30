# swd debug port with a memory behind it, as inside a microcontroller, swclk uio2, swdio uio3
# a 32 bit word at byte address a is our data words a/2 and a/2+1, so a debugger reads and writes all 1024 bytes
# bytes 0 to 0x67 hold words of this program itself
.equ LO 0               # answers to reads, numbered from memory port, read, a2, a3 with memory port as bit 0
.equ HI 16
.equ ACK 32             # answers for debug port and memory port, 1 ok, 4 fault
.equ BANK 34            # 4 while a host sees last bank of its memory port
.equ PLO 36             # memory port, size, address, 0 and 0, then its last bank, 0, 0, no table, id
.equ PHI 44
.word LO 0 0 0x1477 0 0 0 0 0 0 0 0 0 0 0 0 0
.word HI 0 0 0x2ba0 0 0 0 0 0 0 0 0 0 0 0 0 0
.word ACK 1 1 0
.word PLO 0x0052 0 0 0 0 0 0xffff 0x0011
.word PHI 0x0300 0 0 0 0 0 0xffff 0x2477

        wire in=uio3 ck=uio2 out=uio3
        mode lsb
        do 1 { now: dz }
        spawn memory
dead:   mov h, dead             # only a line reset wakes this port
        do 16 { rise: is1 }
        do 16 { rise: is1 }
        do 9 { rise: is1 }
seen:   mov h, live
ones:   do 1 { rise: is1 }
        jmp ones

write:  do 1 { rise: dz ; rise: }
        beq z, 0, abort
        mov h, spoilt
        do 16 { rise: get }
        mov y, io
        do 16 { rise: get }
        mov q, io
        xor p, y, q
        par io, p, 0xffff
        do 1 { rise: ismatch }
        mov h, start
        do 1 stream { rise: is0 }
        push 0, z               # memory port gets this while a next start bit may come
        push 0, y
        push 0, q
        sync
live:   mov h, start
idle:   do 16 { rise: is0 }
        jmp idle

start:  mov h, dead
        do 5 { rise: get }      # memory port, read, a2, a3, parity
        mov x, io
        par y, x, 31
        bne y, 0, dead
        do 1 { rise: is0 }      # stop
        and z, x, 1
        ld p, [z+ACK]
        and z, x, 15
        do 1 { rise: is1 }      # park
        mov io, p
        do 3 { rise: put }
        bne p, 1, refuse
        bclr z, 1, write
        ld io, [z+LO]
        do 16 stream { rise: put }
        ld io, [z+HI]
        ld p, [z+LO]
        ld q, [z+HI]
        xor p, q
        par p, p, 0xffff
        bclr z, 0, tail
        push 0, z               # memory port gets a value for its next read
tail:   sync
        mov io, p
        do 1 { rise: put }
        do 1 { rise: dz ; rise: }
        jmp live

refuse: do 1 { rise: dz ; rise: }
        ld y, [LO+6]
        bclr y, 0, live         # with overrun detection a host sends its data all the same
skip:   do 16 { rise: }
        do 16 { rise: }
        do 1 { rise: }
        jmp live
abort:  push 0, z               # clears a fault
        jmp skip

spoilt: add q, 1
        bne q, 0, fault
        mov h, dead             # all ones so far, so this may be a line reset
        do 15 { rise: is1 }
        jmp seen
fault:  mov h, start
        do 1 stream { rise: is0 }
        mov z, 16
        push 0, z
        sync

# takes a number for a read, and a number and both halves for a write, or 0 to clear a fault and 16 to make one
memory: pull x, 0
        bset x, 1, read
        ld y, [LO+6]
        beq x, 0, clear
        beq x, 16, spoil
        pull y, 0
        pull p, 0
        beq x, 4, power
        beq x, 8, bank
        beq x, 5, address
        bne x, 13, memory       # nothing else changes
        ld z, [PLO+1]
        shr z, 1
        st y, [z]
        st p, [z+1]
        jal q, next
        jmp memory
address: st y, [PLO+1]
        st p, [PHI+1]
        jmp memory
power:  and q, p, 0x5000        # each power a host wants is on at once
        shl q, 1
        or p, q
        and y, 0xff0d
        st y, [LO+6]
        st p, [HI+6]
        jmp memory
bank:   shr y, 5
        and y, 4
        st y, [BANK]
        jmp memory

clear:  and y, 0xff0d
        mov z, 1
        jmp flags
spoil:  or y, 0x80
        mov z, 4
flags:  st y, [LO+6]
        st z, [ACK+1]
        jmp memory

read:   shr z, x, 2
        ld y, [BANK]
        add z, y
        beq z, 3, fetch
        ld y, [z+PLO]
        ld p, [z+PHI]
        jmp ready
fetch:  jal q, next
        shr z, 1
        ld y, [z]
        ld p, [z+1]
ready:  st y, [LO+3]            # any later read of this port and of its last value finds it
        st y, [LO+7]
        st y, [LO+11]
        st y, [LO+15]
        st y, [LO+14]
        st p, [HI+3]
        st p, [HI+7]
        st p, [HI+11]
        st p, [HI+15]
        st p, [HI+14]
        jmp memory
next:   ld z, [PLO+1]           # address goes on by 4, z keeps this one
        add x, z, 4
        st x, [PLO+1]
        jr q
