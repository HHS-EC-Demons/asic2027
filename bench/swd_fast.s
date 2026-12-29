# swd host as programs/swd_host.s, but a burst starts at once and not from an earlier edge, swclk uio2, swdio uio3
# queue 0 takes a command, bit 0 ap, bit 1 read, bits 2 and 3 address, then low and high half of a write
# 0x100 sends a line reset, 0x200 first moves a jtag port over to swd
# queue 1 gives an ack, plus 8 for bad parity, then low and high half of a read
.equ LOW 2              # clocks swclk stays low
.equ HIGH 2             # and high
.equ TRIES 100          # sends again this often after a wait

        wire in=uio3 ck=uio2 out=uio3
        mode lsb
        mov p, LOW
        mov q, HIGH
        do 1 { now: d1 c1 }
next:   pull x, 0
        bset x, 8, reset
        bset x, 9, switch
        par z, x, 15
        shl z, 4
        or x, z
        shl y, x, 1
        or y, 0x81              # start, four bits, parity, stop, park
        bset x, 1, send
        pull x, 0
        st x, [my]
        par z, x, 0xffff
        pull x, 0
        st x, [my+1]
        par x, x, 0xffff
        xor z, x
        st z, [my+2]
send:   mov x, TRIES
again:  do 1 { now: }
        mov io, y
        do 8 now { q: put c0 ; p: c1 }
        do 1 now { q: dz c0 ; p: c1 }
        do 3 now { q: c0 ; p: c1 get }
        bset y, 2, read
        do 1 now { q: c0 ; p: c1 }  # turnaround
        mov z, io
        bne z, 1, bad
        ld io, [my]
        do 16 now { q: put c0 ; p: c1 }
        ld io, [my+1]
        do 16 now { q: put c0 ; p: c1 }
        ld io, [my+2]
        do 1 now { q: put c0 ; p: c1 }
        do 8 now { q: d0 c0 ; p: c1 }
        push 1, z
        jmp next

read:   mov z, io
        bne z, 1, turn
        do 16 now { q: c0 ; p: c1 get }
        mov x, io
        do 16 now { q: c0 ; p: c1 get }
        mov y, io
        do 1 now { q: c0 ; p: c1 get }
        do 1 now { q: c0 ; p: c1 }
        do 8 now { q: d0 c0 ; p: c1 }
        xor z, x, y
        par z, z, 0xffff
        xor z, z, io            # 1 if parity is wrong
        shl z, 3
        or z, 1
        push 1, z
        push 1, x
        push 1, y
        jmp next

turn:   do 1 now { q: c0 ; p: c1 }
bad:    do 8 now { q: d0 c0 ; p: c1 }
        bne z, 2, give          # only a wait is worth another try
        dec x, again
give:   push 1, z
        jmp next

switch: jal y, ones
        mov io, 0xe79e
        do 16 now { q: put c0 ; p: c1 }
reset:  jal y, ones
        do 8 now { q: d0 c0 ; p: c1 }
        push 1, zero
        jmp next
ones:   mov z, 4
        do 1 { now: d1 }
more:   do 14 now { q: c0 ; p: c1 }
        dec z, more
        do 1 { now: }
        jr y
