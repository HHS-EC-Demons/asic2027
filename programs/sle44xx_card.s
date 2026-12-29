# sle4442 memory card, rst ui0, clk ui1, io uio0 with a pull up, 256 bytes at data words 256 to 511
.equ BOTH 255           # clk cycles to erase and write a byte
.equ ONE 124            # clk cycles to do one of them
.equ KEPT 0             # 2 words, a 0 keeps one of first 32 bytes from any change
.equ SAFE 2             # tries left as 3 ones, then 3 bytes of a secret code
.equ OPEN 6             # bit 0 once a try is spent, bits 1 to 3 for right bytes of a code
.equ IMG 256
.equ STILL 12           # 200 ns, shorter pulses stay out
.word KEPT 0xffff 0xffff 7 0xff 0xff 0xff 0

        clean net0, uio0, STILL
        mode lsb od
ready:  mov h, stop
        guard ui0 high
        wire in=ui1 ck=net0
        do 1 { fall: is1 }      # start, io falls while clk is high
begin:  mov h, moved
        wire in=net0 ck=ui1
        do 16 { rise: get ; fall: issame }
        mov x, io
        do 8 { rise: get ; fall: issame }
        mov y, io
        mov h, stop
        wire in=ui1 ck=net0
        do 1 { rise: is1 }      # stop, io rises while clk is high
        wire ck=ui1 out=uio0
        shr z, x, 8
        and x, 255
        beq x, 0x30, main
        beq x, 0x31, code
        beq x, 0x34, bits
        beq x, 0x33, check
        beq x, 0x39, safe
        beq x, 0x3c, lock
        bne x, 0x38, ready
        jal q, may
        ld x, [z+IMG]
        st y, [z+IMG]

# takes as long as going from x to y, ones need an erase and zeros a write
spend:  and p, x, y
        xor q, p, x
        xor p, y
        mov y, ONE
        beq q, 0, busy
        beq p, 0, busy
        mov y, BOTH
        jmp busy
none:   mov y, 2
busy:   do 1 { fall: d0 }
hold:   do 1 { fall: }
        dec y, hold
        do 1 { now: dz }
        jmp ready

main:   ld io, [z+IMG]
        do 8 { fall: put }
        add z, 1
        bne z, 256, main
free:   do 1 { fall: dz }
        jmp ready

bits:   ld io, [KEPT]
        do 16 { fall: put }
        ld io, [KEPT+1]
        do 16 { fall: put }
        jmp free

# a code reads as 0 until somebody has shown it
code:   mov z, 0
        ld y, [OPEN]
part:   ld x, [z+SAFE]
        beq z, 0, show
        beq y, 15, show
        mov x, 0
show:   mov io, x
        do 8 { fall: put }
        add z, 1
        bne z, 4, part
        jmp free

check:  sub x, z, 1
        bge x, 3, none
        ld x, [z+SAFE]
        xor x, y
        bne x, 0, none
        mov x, 1
        shl x, z
        ld y, [OPEN]
        or y, x
        st y, [OPEN]
        jmp none

safe:   bge z, 4, none
        bne z, 0, byte
        and y, 7
byte:   ld x, [z+SAFE]
        ld q, [OPEN]
        beq q, 15, keep
        bne z, 0, none
        and y, x
        xor q, y, x
        beq q, 0, none          # a try has to go
        mov q, 1
        st q, [OPEN]
keep: st y, [z+SAFE]
        jmp spend

lock:   bge z, 32, none
        jal q, may
        ld x, [z+IMG]
        xor x, y
        bne x, 0, none          # data has to match
        mov y, 1
        shl y, z
        shr z, 4
        ld x, [z+KEPT]
        xor y, x
        st y, [z+KEPT]
        jmp spend

# goes on at q if byte z may change
may:    ld x, [OPEN]
        bne x, 15, none
        bge z, 32, yes
        ld x, [KEPT]
        blt z, 16, low
        ld x, [KEPT+1]
low:    shr x, z
        bclr x, 0, none
yes:    jr q

moved:  mov x, pins             # io moved while clk was high
        bset x, 8, rst
        bset x, 0, ready
        jmp begin

# rst alone ends a command, and with a clk pulse a card answers with its first 4 bytes
stop:   mov x, pins
        bclr x, 8, ready
rst:    mov h, ready
        guard ui0 low
        wire ck=ui1 out=uio0
        do 1 { now: dz }
        do 1 { rise: }
        mov h, answer
        do 1 stream { rise: }
        sync
answer: mov h, stop
        guard ui0 high
        mov z, 0
        ld io, [IMG]
        do 8 now { fall: put }
next:   add z, 1
        ld io, [z+IMG]
        do 8 { fall: put }
        bne z, 3, next
        jmp free
