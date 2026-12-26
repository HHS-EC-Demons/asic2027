# 74hc595 chain out and 74hc165 chain in, 16 bits each at once
# ser uio1, qh uio2, both clocks uio3, rclk uio0, sh/ld uio4
# queue 0 takes 16 bits for 595s, queue 1 gives 16 bits from 165s
.equ HALF 4

        wire in=uio2 ck=uio3 out=uio1
        mov p, HALF
        pin uio0, low
        pin uio4, high
        do 1 { now: d0 c0 }
next:   pull x, 0
        pin uio4, low           # 165s load their inputs
        do 1 { now: ; p: }
        pin uio4, high
        do 1 { now: ; p: }
        mov io, x
        do 16 now { p: put c0 ; p: get c1 }
        do 1 { now: ; p: c0 }
        pin uio0, high          # 595s show what they hold
        push 1, io
        do 1 { now: ; p: }
        pin uio0, low
        jmp next
