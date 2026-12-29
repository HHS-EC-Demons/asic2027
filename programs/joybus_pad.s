# joybus pad for n64 or gamecube on uio0
# from ROWS, four words for each command, its byte, how many bytes follow it, where its answer is
# and how long, then a row of 0x100, answers hold a byte in each data word
.equ US 60
.equ LIMIT 900          # 15 us, a longer gap inside a command drops it
.equ STILL 12           # 200 ns, shorter pulses stay out
.equ ROWS 0
.equ KIND 16
.equ PAD 24             # host keeps buttons and sticks here
.word ROWS 0x01 0 PAD 4  0x00 0 KIND 3  0xff 0 KIND 3  0x100
.word KIND 5 0 2
.word PAD 0 0 0 0

        clean net0, uio0, STILL
        wire in=net0 ck=net0 out=uio0
        mov h, quiet
quiet:  mode od
        mov p, 10*US            # a wire high for 10 us is between commands
        do 1 { now: dz }
        do 1 { high: }
        mov p, 2*US
        mov q, LIMIT
        do 1 { fall: ; p: get } # first bit may come at any time
        mode od limit
        mov x, io
        do 7 { fall: ; p: get }
        shl x, 7
        or x, io
        mov z, ROWS
row:    ld y, [z]
        beq y, 0x100, quiet
        sub y, x
        beq y, 0, found
        add z, 4
        jmp row
found:  ld y, [z+1]
        beq y, 0, reply
skip:   do 8 { fall: ; p: get }
        mov x, io
        dec y, skip
reply:  mov p, 150
        do 1 { high: }          # 2.5 us after a stop bit
        ld y, [z+3]
        ld z, [z+2]
        mov p, US
        mov q, 2*US
byte:   ld x, [z]
        rev x, x, 8
        or x, 0x100             # ends up alone after 8 shifts
bit:    mov io, x
        do 1 { p: d0 ; p: put } # low 1 us for a 1, 3 us for a 0
        shr x, 1
        do 1 { q: dz }
        bne x, 1, bit
        add z, 1
        dec y, byte
        do 1 { p: d0 ; q: dz }  # stop bit is 2 us
        jmp quiet
