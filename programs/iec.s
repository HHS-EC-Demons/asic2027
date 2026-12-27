# commodore serial bus, which is ieee 488 on three wires, each only pulled low
# attention uio0, clock uio1, data uio2, start at ctrl or at drive
# every word is a byte, plus 0x100 under attention, plus 0x200 on a last one
#   ctrl   queue 0 takes bytes to send, and 0x400 to turn around and read up to a last byte into queue 1
#          queue 2 gives 0 after each unlisten or untalk, 1 if a device did not answer
#   drive  queue 1 gives commands for ADDR and data, queue 0 takes data to send once told to talk
.equ ADDR 8
.equ US 60

ctrl:   wire in=uio2 ck=uio1 out=uio2
        mode od lsb
take:   mov h, absent
        pull x, 0
        bset x, 8, order
        bset pins, 0, calm
        mov p, 30*US
        do 1 { now: ; p: }
        bset x, 10, read
        pin uio0, off           # listeners stay, and data follows
calm:   jal y, say
        jmp take

order:  bclr pins, 0, going
        pin uio0, low
        mov p, 1000*US
        do 1 { now: d1 c0 ; p: }        # every device answers within 1 ms
going:  jal y, say
        beq x, 0x13f, done
        bne x, 0x15f, take
done:   mov p, 30*US
        do 1 { p: }
        pin uio0, off
        pin uio1, off
        do 1 { p: }
        push 2, zero
        jmp take

read:   do 1 { now: d0 }
        pin uio0, off
        mode od lsb limit
        mov q, 1000*US
        do 1 { now: c1 ; fall: }        # a talker takes over this clock
        mov h, eoi
more:   jal y, hear
        push 1, x
        bclr x, 9, more
        jmp take

absent: pin uio0, off
        pin uio1, off
        pin uio2, off
skip:   beq x, 0x13f, none      # drop what this device should have got
        beq x, 0x15f, none
        pull x, 0
        jmp skip
none:   mov x, 1
        push 2, x
        jmp ctrl

drive:  guard off
        pin uio1, off
        pin uio2, off
        wire in=uio2 ck=uio0 out=uio2
        mode inv_ck
        mov p, 2*US
        do 1 { now: }
        do 1 { high: }          # attention is low
attn:   guard off
        bset pins, 0, drive
        wire in=uio2 ck=uio1 out=uio2
        mode od lsb
        do 1 { now: d0 c1 }     # every device answers, meant or not
        mov z, 0
        mov h, end
        guard uio0 high
next:   jal y, hear
        bge x, 0x60, second
        mov z, 0
        beq x, 0x3f, next
        beq x, 0x5f, next
        beq x, 0x20+ADDR, mine
        beq x, 0x40+ADDR, mine
        mov p, 60*US
        do 1 { p: d1 }          # someone else is meant
        mov h, drive
        do 1 stream { p: }
        sync
mine:   mov z, x
        jmp tell
second: beq z, 0, next
tell:   or x, 0x100
        push 1, x
        jmp next

end:    bclr pins, 0, eoi       # attention is still low, so its controller was slow
        beq z, 0, drive
        guard uio0 low
        bset z, 6, turn
        mov h, trip
data:   jal y, hear
        push 1, x
        jmp data
trip:   bset pins, 0, eoi
        jmp attn

turn:   mov h, attn
        mov p, 10*US
        do 1 { high: }          # controller let its clock go
        do 1 { now: d1 c0 }
give:   pull x, 0
        jal y, say
        bclr x, 9, give
        mov p, 70*US
        do 1 { p: }
        jmp drive

# sends x, clock is low before and after
say:    mov p, 100*US
        do 1 { now: ; p: c1 is0 }       # ready, and a listener has to hold data low
        wire in=uio2 ck=uio2 out=uio2
        bclr x, 9, ready
        do 1 { rise: ; fall: }  # a listener notices a last byte by 200 us of silence
ready:  mov p, 40*US
        do 1 { high: }          # all listeners are ready
        wire in=uio2 ck=uio1 out=uio2
        mov p, 60*US
        mov q, 70*US
        mov io, x
        do 8 now { p: put c0 ; q: c1 }
        do 1 { p: d1 c0 }
        wire in=uio2 ck=uio2 out=uio2
        mode od lsb limit
        mov q, 1000*US
        do 1 { fall: }          # taken
        mode od lsb
        wire in=uio2 ck=uio1 out=uio2
        jr y

# gets x, data is low before and after
hear:   mov x, 0
        mov p, 10*US
        do 1 { high: }          # talker is ready
        mode od lsb limit
        mov q, 250*US
        do 1 { now: d1 ; fall: }        # goes to eoi if no clock comes
bits:   mode od lsb
        do 8 { rise: get }
        or x, io
        mov p, 20*US
        do 1 { fall: ; p: d0 }  # taken
        jr y
eoi:    mov x, 0x200
        mode od lsb
        mov p, 80*US
        do 1 { now: d0 ; p: d1 }
        do 1 { fall: }
        jmp bits
