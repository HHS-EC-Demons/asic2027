# usb low speed listener, d+ uio0 and d- uio1, drives neither
# queue 1 gives bytes of each packet from pid to checksum, and bit 15 marks a pid
.equ BIT 40             # clocks

        wire in=uio0 ck=uio1
apart:  mov h, apart
        mode
low:    mov p, BIT/2
        do 1 { fall: }          # d- falls where a sync begins
        do 1 { p: get }
        mov x, io
        bclr x, 0, low          # both lines go low where a packet ends
        mov p, BIT
        mov q, BIT/2
        mode lsb nrzi sync stuff=6
        do 15 { p: get ispair } # rest of a sync, then a pid
        mov x, io
        shr y, x, 7
        and x, 127
        bne x, 64, apart
        or y, 0x8000
byte:   push 1, y
        do 8 { p: get ispair }  # until both lines go low
        mov y, io
        jmp byte
