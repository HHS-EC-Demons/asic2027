# digital caliper sender, clock uo0 rests high, data uo1
# queue 0 takes a reading, low 16 bits then 8 more, and it goes out low bit first until a next one comes
# bits 0 to 19 count steps of 0.01 mm, bit 20 is minus, bit 23 means steps of 0.0005 inch
.equ HALF 5250          # half a clock, 87.5 us
.equ REST 86            # times 1.4 ms between packets, for 8 packets a second
.equ READING 0
.word READING 0 0

        spawn send
take:   pull x, 0
        pull y, 0
        st x, [READING]
        st y, [READING+1]
        jmp take

send:   wire ck=uo0 out=uo1
        mode lsb
        mov p, HALF
        do 1 { now: d0 c1 }
loop:   mov z, REST
rest:   do 16 { p: }
        dec z, rest
        ld x, [READING]
        ld y, [READING+1]
        mov io, x
        do 16 { p: put c0 ; p: c1 }
        mov io, y
        do 8 { p: put c0 ; p: c1 }
        jmp loop
