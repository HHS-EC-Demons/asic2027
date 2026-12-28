# am230x and dht11 listener on uio0, drives nothing
# queue 1 gives five bytes of each answer
.equ MID 2880           # 48 us, a high lasts 26 for a 0 and 70 for a 1
.equ LIMIT 13200        # 220 us, longer than any wait inside an answer

        wire in=uio0 ck=uio0
        mov h, idle
idle:   mode
        do 1 { fall: }
        mov p, 3000
        do 15 { p: is0 }        # a host pulls low for 0.75 ms or more
        do 1 { rise: }
        mov q, 60000
        mode limit
        do 1 { fall: }          # a sensor pulls low, then lets go
        mov q, LIMIT
        do 1 { rise: ; fall: }
        mov p, MID
        mov z, 5
byte:   do 8 { rise: ; p: get }
        push 1, io
        dec z, byte
        jmp idle
