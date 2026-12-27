# lpc host with its own slow clock of 0.8 to 2.9 mhz, for devices which allow less than 33 mhz
# lclk uo0, /lframe uo1, /lreset uo2, lad0 to lad3 on uio0 to uio3
# queue 0 takes how many nibbles to send plus 16 times how many to read, up to 15 and 4
#   then nibbles to send, four to a word and first one high, from a start field up to a turnaround
# queue 1 gives a sync from its device, 0 if all went well, 10 for an error, 15 if nobody answered
#   then for reads a word of nibbles, first one low
.equ RESET 6000         # 100 us

        pin uo2, low
        pin uo1, high
        pin uo0, high
        mov p, RESET
        do 1 { now: ; p: }
        pin uo2, high

main:   pull x, 0
        shr y, x, 4
        st y, [my]
        and q, x, 15
        pin uo1, low            # start field
word:   pull y, 0
        mov p, 4
each:   shr x, y, 12
        jal z, give
        pin uo1, high
        shl y, 4
        dec q, left
        mov x, 15
        jal z, give
        pin uo0, low
        jal z, free
        pin uo0, high
        mov p, 3                # clocks of silence to put up with
sync:   jal z, take
        beq x, 5, sync
        beq x, 6, sync
        bne x, 15, heard
        dec p, sync
        push 1, x
        pin uo1, low            # stop this cycle
        mov q, 4
stop:   jal z, give
        dec q, stop
        pin uo1, high
        jal z, free
        jmp rest
left:   dec p, each
        jmp word
heard:  push 1, x
        ld q, [my]
        beq q, 0, rest
        mov y, 0
        mov p, 0
read:   jal z, take
        shl x, p
        or y, x
        add p, 4
        dec q, read
        push 1, y
rest:   mov q, 4                # turnaround and two more clocks
clock:  jal z, take
        dec q, clock
        jmp main

# sends a nibble
give:   pin uo0, low
        bset x, 0, one0
        pin uio0, low
        jmp lad1
one0:   pin uio0, high
lad1:   bset x, 1, one1
        pin uio1, low
        jmp lad2
one1:   pin uio1, high
lad2:   bset x, 2, one2
        pin uio2, low
        jmp lad3
one2:   pin uio2, high
lad3:   bset x, 3, one3
        pin uio3, low
        jmp up
one3:   pin uio3, high
up:     pin uo0, high
        jr z

take:   pin uo0, low
        mov x, pins
        pin uo0, high
        and x, 15
        jr z

free:   pin uio0, off
        pin uio1, off
        pin uio2, off
        pin uio3, off
        jr z
