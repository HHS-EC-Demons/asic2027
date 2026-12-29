# dht22 reader on uio0
# any word in queue 0 starts a reading, queue 1 gives 0, then humidity and temperature in tenths
# or only 1 if nothing answers in time, or 2 for a bad checksum
.equ START 33000        # half of start pulse, 1.1 ms in all
.equ MID 2880           # 48 us, a high lasts 26 for a 0 and 70 for a 1
.equ LIMIT 13200        # 220 us, longer than any wait inside an answer
.equ STILL 12           # 200 ns, shorter pulses stay out

        clean net0, uio0, STILL
        wire in=net0 ck=net0 out=uio0
        mode od limit
        mov h, lost
loop:   pull x, 0
        mov p, START
        mov q, LIMIT
        do 1 { now: d0 }
        do 1 { p: }
        do 1 { p: dz }
        do 1 { fall: ; rise: }  # sensor pulls low, then lets go
        do 1 { fall: }
        mov p, MID
        do 16 { rise: ; p: get }
        mov x, io
        do 16 { rise: ; p: get }
        mov y, io
        do 8 { rise: ; p: get }
        mov z, io
        shr p, x, 8             # checksum is a sum of four bytes
        add p, x
        shr q, y, 8
        add p, q
        add p, y
        sub p, z
        and p, 255
        bne p, 0, bad
        push 1, zero
        push 1, x
        push 1, y
        jmp loop
bad:    mov x, 2
        push 1, x
        jmp loop
lost:   do 1 { now: dz }
        mov x, 1
        push 1, x
        jmp loop
