# uart receiver for an unknown rate, which drops a wrong one sooner than uart_guess
# a guard ends a guess on a first rise inside its start bit, so a spike there ends a right one too
.equ RATES 0
.word RATES 65 130 260 521 1042 1563 3125 6250   # clocks per bit

        wire in=ui0 ck=ui0
        mode lsb
        mov h, start
start:  fork 8
        add z, x, RATES
        ld p, [z]
        shr p, 1                # half a bit
        shr q, p, 1             # a quarter
        mov z, 0
look:   do 1 { fall: }
        guard ui0 high          # no rise until three quarters of a start bit
        do 1 { q: ; p: is0 }
        guard off
        do 8 { p: get ; p: issame }
        do 1 { p: is1 }
        st io, [my+z]           # keep bytes in a private page while rivals live
        add z, 1
        claim z < 16
        bclr stat, 4, look      # bit 4 is set once no rival is left
        shl y, id, 4
        add y, 256              # where this page sits in shared memory
        spawn dump
        mov h, next
next:   do 1 { fall: ; q: is0 }
        do 1 { p: is0 }
        do 8 { p: get ; p: issame }
        do 1 { p: is1 }
        push 2, io
        jmp next

dump:   push 1, p               # half a bit in clocks, then kept bytes, then new ones
        mov x, z
        mov z, y
old:    ld y, [z]
        push 1, y
        add z, 1
        dec x, old
new:    pull x, 2
        push 1, x
        jmp new
