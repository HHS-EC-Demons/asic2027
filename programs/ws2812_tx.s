# ws2812 or sk6812 led strip on uo0
# host puts a frame in data words from FRAME, two bytes a word, high byte first
# queue 0 takes a byte count, queue 1 gives 0 once strip has latched
.equ FRAME 0
.equ ZERO 24            # clocks high for a 0, 0.4 us
.equ ONE 48             # clocks high for a 1, 0.8 us
.equ BIT 75             # 1.25 us
.equ LATCH 18000        # 300 us low ends a frame

        spawn cut
        wire ck=net0 out=uo0
        mov q, ZERO
        do 1 { now: d0 c0 }
loop:   pull x, 0
        mov z, FRAME
        ld y, [z]
        mov p, BIT-ZERO
        do 1 { now: }
        shr io, y, 8            # comes after now, since any do takes a waiting word
        do 8 stream { p: d1 c1 ; q: put c0 }    # ends once io runs dry
next:   dec x, low
        jmp done
low:    mov io, y
        dec x, high
        jmp done
high:   add z, 1
        ld y, [z]
        shr io, y, 8
        jmp next
done:   sync
        mov p, LATCH
        do 1 { p: }
        push 1, zero
        jmp loop

# drops wire at end of a 1, so each bit has three edges from two threads
cut:    wire ck=net0 out=uo0
        mov p, ONE-ZERO-1
        do 1 stream { fall: ; p: d0 }
        sync
