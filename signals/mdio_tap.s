# mdio listener, mdc uio0, mdio uio1, drives neither
# queue 1 gives two words a frame, 15 bits up to its turnaround and 16 bits of data

        mark uio0
        rewind 4
        mode tape
        wire in=tape1 ck=tape0
idle:   mov x, 0                # ones in a row
bit:    do 1 { rise: ; now: get }
        mov y, io
        bclr y, 0, begin
        bset x, 5, bit
        add x, 1
        jmp bit
begin:  blt x, 17, idle         # a zero after more than 16 ones begins a frame
        do 15 { rise: ; now: get }
        push 1, io
        do 16 { rise: ; now: get }
        push 1, io
        jmp idle
