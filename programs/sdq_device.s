# sdq accessory on uio0, tells a phone what it is
# answers request 0x74 with 0x75, six bytes kept in data words 0 to 5, and a checksum
# queue 1 gives first byte of any other good request, needs polynomial 0x8c in slot 1
.equ ID 0
.word ID 0x10 0x0c 0 0 0 0
.equ SHORT 102          # 1.7 us low for a 1
.equ LONG 420           # 7 us low for a 0
.equ GAP 210            # 3.5 us from a 0 to next bit
.equ STOP 780           # 13 us more after each byte
.equ LOOK 255           # 4.25 us, a shorter low is a 1
.equ BREAK 600          # 10 us, a longer low starts or ends a request
.equ STILL 12           # 200 ns, shorter pulses stay out

        clean net0, uio0, STILL
        wire in=net0 ck=net0 out=uio0
        mode od lsb
        do 1 { now: dz }
fresh:  mov x, 0xff             # checksum
        mov q, 0                # first byte plus 0x100
clear:  mov z, 0x100            # moves to bit 0 in 8 shifts
bit:    do 1 { fall: }
        mov y, t
        do 1 { rise: }
        sub y, t, y
        bge y, BREAK, ended
        bge y, LOOK, bit0
        or z, 0x200
bit0:   shr z, 1
        bclr z, 0, bit
        shr z, 1
        crc z, 8, slot1
        bne q, 0, clear
        add q, z, 0x100
        jmp clear
ended:  bne x, 0, fresh         # wrong checksum, or no byte yet
        bne z, 0x100, fresh
        beq q, 0x174, answer
        and q, 0xff
        push 1, q
        jmp fresh

answer: mov x, 0xff
        mov z, ID-1
        mov p, 300              # 5 us after a break
        mov y, 0x75
send:   crc y, 8, slot1
byte:   or y, 0x100
more:   mov io, y
        mov q, SHORT
        do 1 { p: d0 ; q: put }
        mov q, LONG-SHORT
        do 1 { q: dz }
        mov p, GAP
        shr y, 1
        bne y, 1, more
        mov p, GAP+STOP
        add z, 1
        ld y, [z]
        blt z, ID+6, send
        mov y, x                # checksum goes last
        beq z, ID+6, byte
        jmp fresh
