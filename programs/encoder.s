# rotary encoder of a knob, a motor or a mouse, a on uo0 leads b on uo1 while a position rises
# queue 0 takes a signed number of edges, queue 1 gives 0 once all are out
.equ EDGE 3000          # 50 us from edge to edge

        wire ck=uo1 out=uo0
        mov p, EDGE
        mov z, both0
        do 1 { now: d0 c0 }
        jmp next
turn:   dec x, edge
        push 1, zero
next:   pull x, 0
        mov y, 0
        bclr x, 15, up
        sub x, zero, x
        mov y, 1
up:     add x, 1
        do 1 { now: }           # time counts from here
        jmp turn
edge:   jr z

both0:  beq y, 0, up1
        do 1 { p: c1 }
        mov z, only_b
        jmp turn
up1:    do 1 { p: d1 }
        mov z, only_a
        jmp turn
only_a: beq y, 0, up2
        do 1 { p: d0 }
        mov z, both0
        jmp turn
up2:    do 1 { p: c1 }
        mov z, both1
        jmp turn
both1:  beq y, 0, up3
        do 1 { p: c0 }
        mov z, only_a
        jmp turn
up3:    do 1 { p: d0 }
        mov z, only_b
        jmp turn
only_b: beq y, 0, up4
        do 1 { p: d1 }
        mov z, both1
        jmp turn
up4:    do 1 { p: c0 }
        mov z, both0
        jmp turn
