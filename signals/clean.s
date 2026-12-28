
# cleans ui0 for another thread
# net0 follows ui0 STILL clocks later without spikes shorter than this
# net1 follows net0 without LATE first clocks of each high pulse
.equ STILL 3*60
.equ LATE 32*60

clean:  wire ck=ui0 out=net0
        do 1 { now: d0 }
        mov p, STILL
calm:   mode
        do 1 { high: d1 }       # high for so long without a break
        mode inv_ck
        do 1 { high: d0 }       # low for so long
        jmp calm

shape:  wire ck=net0 out=net1
        do 1 { now: d0 }
        mov p, LATE
part:   do 1 { rise: }
        do 1 { p: d1 }
        do 1 { fall: d0 }
        jmp part
