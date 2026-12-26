# modbus rtu responder, 8e1, di uo0, de uo1, ro ui0
# 64 holding registers at data words 0 to 63, functions 3, 6 and 16
.equ BIT 521
.equ ADDR 17
.equ NREG 64
.equ CHARS BIT*17               # one and a half characters
.equ T15 CHARS+(((CHARS-45000)>>40)&1)*(45000-CHARS)    # or 750 us when longer
.equ BUF 320                    # private pages of slots 4 to 15, one byte per word

        wire in=ui0 ck=ui0 out=uo0
        mode lsb
        do 1 { now: d1 }
        pin uo1, low
junk:   guard off               # wait for silence of 3.5 characters
        idle
        mov q, T15/12
        mov h, junk
        guard ui0 low
        do 13 now { q: }
        do 16 { q: }
        guard off
fresh:  mov p, BIT/2
        mov q, T15/12
        mov x, 0xffff           # crc
        mov z, 0
        do 1 { fall: }
byte:   guard off
        mov h, junk
        do 1 { p: is0 }
        do 9 { p: ; p: get }
        do 1 { p: ; p: is1 }
        mov y, io
        st y, [z+BUF]
        crc y, 8, slot1
        add z, 1
        par y, y, 0x1ff
        bne y, 0, junk
        bge z, 192, junk
        mov h, byte
        guard ui0 low
        do 12 { q: }
        mov h, junk             # a byte after 1.5 but before 3.5 characters spoils a frame
        do 16 { q: }
        guard off

        blt z, 4, fresh
        bne x, 0, fresh         # crc over its own crc leaves zero
        ld y, [BUF]
        and y, 0xff
        beq y, 0, mine
        bne y, ADDR, fresh
mine:   st z, [my+2]
        mov z, 2
        jal q, pair
        st y, [my]              # first register
        jal q, pair
        st y, [my+1]            # how many, or a value
        ld y, [BUF+1]
        and y, 0xff
        ld x, [my+2]
        beq y, 16, many
        beq y, 6, one
        beq y, 3, read
        mov x, 1
refuse: st x, [BUF+2]
        ld y, [BUF+1]
        or y, 0x80
        st y, [BUF+1]
        mov z, 3
        jmp reply

read:   bne x, 8, fresh
        ld y, [my+1]
        sub x, y, 1
        bge x, 125, value
        jal q, range
        ld y, [my+1]
        shl y, 1
        st y, [BUF+2]
        ld p, [my]
        mov q, 3
fill:   mov z, p
        ld x, [z]
        add p, 1
        mov z, q
        shr y, x, 8
        st y, [z+BUF]
        st x, [z+BUF+1]
        add q, 2
        ld y, [my+1]
        sub y, 1
        st y, [my+1]
        bne y, 0, fill
        mov z, q
        jmp reply

one:    bne x, 8, fresh
        mov y, 1
        jal q, range
        ld x, [my+1]
        ld z, [my]
        st x, [z]
        jmp echo

many:   ld y, [my+1]
        sub q, y, 1
        bge q, 123, value
        shl y, 1
        sub q, x, y             # nine other bytes in a request
        bne q, 9, value
        ld q, [BUF+6]
        and q, 0xff
        sub q, y
        bne q, 0, value
        ld y, [my+1]
        jal q, range
        ld p, [my]
        mov z, 7
copy:   jal q, pair
        mov q, z
        mov z, p
        st y, [z]
        add p, 1
        mov z, q
        ld y, [my+1]
        sub y, 1
        st y, [my+1]
        bne y, 0, copy
echo:   mov z, 6                # first six bytes of a write come back

reply:  ld y, [BUF]
        and y, 0xff
        beq y, 0, fresh         # broadcast
        st z, [my+2]
        mov x, 0xffff
        mov z, 0
        mov p, BIT
        pin uo1, high
        do 2 now { p: d1 }
next:   ld y, [z+BUF]
        crc y, 8, slot1
        add z, 1
        jal q, say
        ld y, [my+2]
        sub y, z
        bne y, 0, next
        mov y, x
        jal q, say
        shr y, x, 8
        jal q, say
        pin uo1, low
        jmp fresh

value:  mov x, 3
        jmp refuse
range:  ld x, [my]              # y registers from first one must exist
        bge x, NREG, nowhere
        add x, y
        bge x, NREG+1, nowhere
        jr q
nowhere: mov x, 2
        jmp refuse

pair:   ld x, [z+BUF]           # two bytes, high one first
        shl x, 8
        ld y, [z+BUF+1]
        and y, 0xff
        or y, x
        add z, 2
        jr q

say:    and y, 0xff
        par p, y, 0xff
        shl p, 9
        shl y, 1
        or y, p
        or y, 0x400             # stop bit
        mov p, BIT-1
        mov io, y
        do 11 { now: put ; p: }
        jr q
