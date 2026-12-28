
# cleans ui0 for another thread
# net0 follows ui0 STILL clocks later without spikes shorter than this
# net1 follows net0 without LATE first clocks of each high pulse
.equ STILL 3*60
.equ LATE 32*60

clean:  wire in=ui0 ck=ui0 out=net0
        do 1 { now: d0 }
        mov p, STILL
calm:   mov h, calm
        do 1 { rise: }
        do 1 { p: is1 d1 }
busy:   mov h, busy
        do 1 { fall: }
        do 1 { p: is0 d0 }
        jmp calm

shape:  wire ck=net0 out=net1
        do 1 { now: d0 }
        mov p, LATE
part:   do 1 { rise: }
        do 1 { p: d1 }
        do 1 { fall: d0 }
        jmp part
