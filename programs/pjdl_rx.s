# pjdl receiver in mode 1 on uio0, one wire with a pull down, for pjon packets
# queue 1 gives bytes of each frame for ADDR or for all, then 0x100, or 0x200 if its crc is wrong
# a sender which keeps this wire busy after a right frame for ADDR gets 6 as an answer
# polynomial slot 1 must hold 0x97
.equ ADDR 44
.equ US 60
.equ BIT 44*US          # 40, 28 or 26 us in modes 2 to 4
.equ PAD 110*US         # 92, 70 or 65 us

        wire in=uio0 ck=uio0 out=uio0
start:  guard off
        mov h, start
        mode inv_ck
        mov p, 10*BIT
        do 1 { now: }
        do 1 { high: }          # low for longer than any byte
        mode lsb
        do 1 { rise: }
        mode lsb limit
        mov z, 4                # three sync pads start a frame, and a first byte has its own
init:   mov p, PAD-12*US
        jal y, pad
        mov q, BIT/2+17*US
        dec z, next
        mov x, 0
        jal y, bits
        st z, [my+0]
        beq z, 0, take
        bne z, ADDR, start
take:   push 1, z
        mov h, end
        mov p, BIT/2+14*US      # well inside a next sync pad
        do 1 { p: is1 }
        mov p, PAD-36*US
        jal y, pad
        jal y, bits
        jmp take
next:   do 1 { rise: }
        jmp init

end:    guard off               # no sync pad came
        mov h, start
        bne x, 0, wrong
        mov z, 0x100
        push 1, z
        ld z, [my+0]
        beq z, 0, start
        mov q, 40*US
        mov p, 3*US
        do 1 { rise: ; fall: }  # sender keeps its wire busy with short pulses
        do 1 { p: d1 }
        mov p, BIT
        mov q, PAD
        do 1 { q: d0 ; p: d1 }  # one more sync pad in front
        do 1 { q: d0 }
        mov io, 6
        do 8 { p: put }
        do 1 { p: dz }
        jmp start
wrong:  mov z, 0x200
        push 1, z
        jmp start

pad:    guard uio0 low
        do 1 { p: }             # high all along
        guard off
        mov q, 50*US
        do 1 { fall: }
        mov p, BIT/2
        do 1 { p: is0 }
        jr y

bits:   mov p, BIT
        do 8 { p: get }
        mov z, io
        crc z, 8, slot1
        jr y
