# qi charger, hears messages of a device on ui0 behind a demodulator of either polarity
# queue 1 gives header and message, then 0x100 for a good packet or 0x200 for a broken one
.equ BIT 30000          # 500 us

        wire in=ui0 ck=ui0
        mode nrzi lsb limit
        mov p, BIT*3/4
hunt:   mov h, start
        mov q, BIT*3/4
        mov z, 0
ones:   do 1 { edge: }          # two for each 1 of a preamble
        add z, 1
        jmp ones
start:  blt z, 8, hunt
        do 1 { now: get }       # a start bit has no edge half way
        mov y, io               # only its level counts
        mov h, lost
        mov y, 0
        mov z, 0                # checksum
byte:   mov q, BIT/2
        do 10 { edge: ; p: get }        # each bit starts with an edge, a 1 ends on its level before
        mov x, io
        bclr x, 9, lost         # stop bit
        par q, x, 0x1ff
        beq q, 0, lost
        and x, 0xff
        xor z, x
        beq y, 0, header
        dec y, data
        mov x, 0x100
        beq z, 0, tell
lost:   mov x, 0x200
tell:   push 1, x
        mov h, hunt
        mov q, BIT*3/2
rest:   do 1 { edge: }          # a packet is over once edges stop
        jmp rest
header: mov y, 1                # length of a message
        blt x, 0x20, known
        shr y, x, 4
        blt x, 0x80, known
        shr y, x, 3
        sub y, 8
        blt x, 0xe0, known
        shr y, x, 2
        sub y, 36
known:  add y, 1                # and its checksum
data:   push 1, x
        mov q, BIT/2
        do 1 { edge: ; p: get } # next start bit
        beq io, 0, byte
        jmp lost
