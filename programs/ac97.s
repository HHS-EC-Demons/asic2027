# ac'97 controller, a codec gives bit_clk on ui0 and data on ui1, data uo0, sync uo1, reset uo2
# queue 0 takes a register times 256, plus 0x8000 to read, then a value to write or 0, a pair each frame
# queue 1 gives a register and its value whenever a codec answers
# queue 2 takes a left and a right sample for each frame, queue 3 gives those a codec sends
# everything moves on falling edges, so a codec sees a new bit before its next falling edge
.equ CMD 0              # words of next frame from queue 0, one bit early, since codec data comes one bit later
.equ PCM 16             # words from queue 2, both are merged and cleared as they go out
.equ IN 34              # words 0 to 5 of last frame from codec
.word CMD 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
.word PCM 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0

        pin uo0, low
        pin uo1, low
        pin uo2, low            # reset stops bit_clk
        pin net0, low
        spawn frames
        spawn cmd
        spawn play
        spawn answer
        spawn record
        mov p, 120
        do 1 { now: ; p: }
        wire in=ui1 ck=ui0 out=uo0
        mov z, 0
        mov io, 0
        do 16 stream { fall: put get }
        mov io, 0
        pin uo2, high
word:   ld y, [z+CMD]
        ld x, [z+PCM]
        or y, x
        st zero, [z+CMD]
        st zero, [z+PCM]
        mov x, io
        mov io, y               # goes out behind a word on its way
        st x, [z+IN-2]
        add z, 1
        and z, 15
        bne z, 8, word
        pin net0, high          # all threads below work from here to end of a frame
        pin net0, low
        jmp word

frames: wire ck=ui0 out=uo1
        mov io, 0
        do 16 stream { fall: put }
frame:  mov io, 0x0003          # sync leads by one bit
        mov io, 0xfffc
        mov x, 14
rest:   mov io, 0
        dec x, rest
        jmp frame

cmd:    wire ck=net0
ask:    pull x, 0
        pull y, 0
busy:   do 1 { rise: }
        ld z, [IN]
        bclr z, 15, busy        # codec is not ready
        shl z, x, 1
        st z, [CMD+1]
        shr z, y, 3
        st z, [CMD+2]
        shl z, y, 13
        st z, [CMD+3]
        mov z, 0xc000           # slots 1 and 2 are valid
        bclr x, 15, tag
        mov z, 0x8001
tag:    st z, [CMD]
        mov z, 1
        st z, [CMD+15]
        jmp ask

play:   wire ck=net0
pair:   pull x, 2
        pull y, 2
        do 1 { rise: }
        shr z, x, 7
        st z, [PCM+3]
        shl x, 9
        shr z, y, 11
        or x, z
        st x, [PCM+4]
        shl y, 5
        st y, [PCM+5]
        mov z, 0x3000           # slots 3 and 4 are valid
        st z, [PCM]
        mov z, 1
        st z, [PCM+15]
        jmp pair

answer: wire ck=net0
reg:    do 1 { rise: }
        ld x, [IN]
        bclr x, 14, reg
        bclr x, 13, reg
        ld x, [IN+1]
        shr x, 8
        ld y, [IN+2]
        shl y, 4
        ld z, [IN+3]
        shr z, 12
        or y, z
        push 1, x
        push 1, y
        jmp reg

record: wire ck=net0
heard:  do 1 { rise: }
        ld x, [IN]
        bclr x, 12, heard
        bclr x, 11, heard
        ld x, [IN+3]
        shl x, 8
        ld y, [IN+4]
        shr z, y, 8
        or x, z
        shl y, 12
        ld z, [IN+5]
        shr z, 4
        or y, z
        push 3, x
        push 3, y
        jmp heard
