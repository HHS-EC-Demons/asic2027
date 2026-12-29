# jtag device with any registers, tms uio0, tdi uio1, tdo uio2, tck uio3, up to 1 MHz
# queue 2 takes what a scan of n bits shows, n/16+1 words from bit 0 on, and queue 3 gives what came in
# a last word there holds only bits which were left over, since a host knows how long a scan is
# each state is a place in this program, where tms low falls through and tms high goes to h

        wire in=uio0 ck=uio3 out=net0
        spawn echo
        mode lsb
reset:  wire in=uio0 ck=uio3 out=uio2
        mov h, reset
        do 1 { rise: is0 }
idle:   mov h, seldr
stay:   do 1 { rise: is0 }
        jmp stay
seldr:  mov h, selir
        do 1 { rise: is0 }
        jmp capt
selir:  mov h, reset
        do 1 { rise: is0 }
capt:   pull y, 2
        st y, [my]
        mov q, 16                       # bits left in a word
        mov h, ready
        do 1 { rise: is0 }
shift:  mov h, exit1
        wire in=uio1 ck=uio3 out=uio2
        guard net0 high                 # tms was high on last rise
        mov io, y
        do 1 stream now { fall: put ; rise: get }   # first bit out goes at once
bit:    shr y, 1
        dec q, same
        pull y, 2
        st y, [my]
        mov q, 16
        mov io, y                       # next bit out is ready one clock early
        mov x, io
        shr z, 1
        bclr x, 0, word
        or z, 0x8000
word:   push 3, z
        jmp bit
same:   mov io, y
        mov x, io
        shr z, 1
        bclr x, 0, bit
        or z, 0x8000
        jmp bit
exit1:  guard off
        wire in=uio0 ck=uio3 out=uio2
        do 1 { now: dz }
        ld y, [my]                      # program is one bit ahead, so go back for a pause
        mov x, 15
        sub x, q
        shr y, x
        add q, 1
ready:  mov h, update
        do 1 { rise: is0 }
        mov h, exit2
pause:  do 1 { rise: is0 }
        jmp pause
exit2:  mov h, update
        do 1 { rise: is0 }
        jmp shift
update: beq q, 16, done
        shr z, q
        push 3, z
done:   mov h, seldr
        do 1 { rise: is0 }
        jmp idle

echo:   do 16 stream { rise: dcopy }    # net0 holds tms from last rise
        sync
