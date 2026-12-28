# jtag listener, tck uio0, tms uio1, tdi uio2, tdo uio3, drives none of these
# queue 2 gives a scan in pieces of up to 8 bits, three words each
# first 0x100 for an instruction scan plus 0x200 on a last piece plus a count of bits, then tdi, then tdo, first bit highest

        spawn deep
        mark uio0
        rewind 4
        mode tape
        wire in=tape1 ck=tape0
idle:   do 1 { rise: get }      # tms low stays idle
        bclr io, 0, idle
data:   mov p, 0
        do 1 { rise: get }
        bclr io, 0, found
        mov p, 0x100
        do 1 { rise: get }
        bclr io, 0, found
reset:  do 1 { rise: get }      # tms high stays in reset
        bset io, 0, reset
        jmp idle

found:  mov x, 0
        mov y, 0
        mov z, 0
        do 1 { rise: get }      # capture
        bset io, 0, exit
shift:  do 1 { rise: get }
        mov q, io
        wire in=tape2 ck=tape0
        do 1 { now: get }
        shl x, 1
        or x, io
        wire in=tape3 ck=tape0
        do 1 { now: get }
        shl y, 1
        or y, io
        wire in=tape1 ck=tape0
        add z, 1
        bset q, 0, exit
        blt z, 8, shift
        jal q, give
        jmp shift

exit:   do 1 { rise: get }
        bset io, 0, over
pause:  do 1 { rise: get }
        bclr io, 0, pause
        do 1 { rise: get }      # second exit
        bclr io, 0, shift
over:   or p, 0x200
        jal q, give
        do 1 { rise: get }      # after an update
        bset io, 0, data
        jmp idle

give:   or z, p
        push 2, z
        push 2, x
        push 2, y
        mov x, 0
        mov y, 0
        mov z, 0
        jr q
