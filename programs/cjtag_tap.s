# two wire front of a jtag tap, format oscan1, tckc ui0 and tmsc uio0 to a host
# makes tck uo0, tms uo1 and tdi uo2 for a tap with four wires, and takes its tdo on ui1
.equ CODE 0x8c          # 4 bits 1100 for online, then 1000 for oscan1
.equ WIDE 3             # high part of tck

        mode lsb
        pin net0, low
        pin uo0, low
        guard net0 low          # net0 is high while a host has picked this chip
        wire in=ui1 ck=ui0 out=uio0
        mov h, tdo
        spawn tdo
        mov p, WIDE
        mov h, tap
        spawn tap
        wire in=uio0 ck=uio0
        guard ui0 low
        mov h, esc
esc:    do 4 { edge: }          # tmsc moves 4 times while tckc stays high to leave
        pin net0, low
        do 2 { edge: }          # 6 or 7 times to pick
        pin net0, high
        do 2 { edge: }          # more for a reset
        pin net0, low
rest:   do 16 { edge: }
        jmp rest

# a code comes first, then 3 tckc cycles for each tck cycle, with inverse of tdi, tms and tdo
tap:    wire in=uio0 ck=ui0 out=uo2
        mode lsb inv_in
        do 12 { rise: get }
        and x, io, 0xff         # 4 more bits are a check, and probes differ there
        bne x, CODE^0xff, wrong
next:   do 1 { rise: dcopy }
        mode lsb
        wire in=uio0 ck=ui0 out=uo1
        do 1 { rise: dcopy }
        wire ck=ui0 out=uo0
        do 1 { rise: d1 ; p: d0 }
        wire in=uio0 ck=ui0 out=uo2
        mode lsb inv_in
        jmp next
wrong:  pin net0, low
        jmp tap

tdo:    do 12 { rise: }
turn:   do 2 { rise: }
        do 1 { fall: dcopy ; rise: dz }
        jmp turn
