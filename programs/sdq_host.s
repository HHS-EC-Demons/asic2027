# sdq host on uio0, as a phone talks to an accessory over its id wire
# queue 0 takes how many bytes a request has, then those bytes, our chip adds a checksum
# queue 1 gives an answer with its checksum, then 0x100 if all is well, 0x200 if not
# or only 0x300 if nobody answers, needs polynomial 0x8c in slot 1
.equ SHORT 102          # 1.7 us low for a 1
.equ LONG 420           # 7 us low for a 0
.equ GAP 210            # 3.5 us from a 0 to next bit
.equ STOP 780           # 13 us more after each byte
.equ BREAK 840          # 14 us low before and after a request
.equ LOOK 255           # 4.25 us, a wire still low then is a 0
.equ SILENCE 2400       # 40 us without a bit ends an answer
.equ PATIENCE 44000     # an answer has three times this to start, 2.2 ms
.equ STILL 12           # 200 ns, shorter pulses stay out

        clean net0, uio0, STILL
        wire in=net0 ck=net0 out=uio0
        mode od lsb
        do 1 { now: dz }
loop:   pull z, 0
        add z, 1
        mov x, 0xff
        mov q, BREAK
        do 1 { now: d0 ; q: dz }
        mov p, 270
next:   mov y, x
        beq z, 1, byte          # checksum goes last
        pull y, 0
        crc y, 8, slot1
byte:   or y, 0x100             # ends up alone after 8 shifts
bit:    mov io, y
        mov q, SHORT
        do 1 { p: d0 ; q: put }
        mov q, LONG-SHORT
        do 1 { q: dz }
        mov p, GAP
        shr y, 1
        bne y, 1, bit
        mov p, GAP+STOP
        dec z, next
        mov q, BREAK
        do 1 { p: d0 ; q: dz }

        mode od lsb limit
        mov p, LOOK
        mov q, PATIENCE
        mov h, quiet
        mov z, 3
wait:   do 1 { fall: }
        mov x, 0xff
        mov q, SILENCE
        mov h, over
        do 8 now { fall: ; p: get }
heard:  mov y, io
        crc y, 8, slot1
        push 1, y
        do 8 { fall: ; p: get }
        jmp heard
quiet:  dec z, wait
        mov y, 0x300
        jmp tell
over:   mov y, 0x100
        beq x, 0, tell
        mov y, 0x200
tell:   push 1, y
        mode od lsb
        jmp loop
