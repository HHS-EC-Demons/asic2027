# 1-wire device on uio1, a host says what each byte after a reset is
# queue 2 takes a word for each byte, 0x100 hears one, anything below is an answer, and 0x200 marks a last one
# queue 3 gives each byte heard
.equ SAMPLE 1800        # 30 us, when a bit is read and how long a 0 is held
.equ ANSWER 7200        # 120 us of presence
.equ LONG 18000/16      # 300 us low can only be a reset
.equ STILL 12           # 200 ns, shorter pulses stay out

        clean net1, uio1, STILL
        wire in=net1 ck=net1 out=uio1
        mode od lsb
        do 1 { now: dz }
        mov p, SAMPLE
        mov q, ANSWER
wait:   do 1 { fall: }
        mov y, t
        do 1 { rise: }
        sub x, t, y
        shr x, 4
        blt x, LONG, wait
        do 1 { p: d0 ; q: dz }
byte:   pull y, 2
        bset y, 8, hear
        mov io, y
        do 8 { fall: put ; p: dz }
        jmp next
hear:   do 8 { fall: ; p: get }
        push 3, io
next:   bclr y, 9, byte
        jmp wait
