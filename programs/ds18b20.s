# ds18b20 thermometer on uio0, or any 1-wire device with only a rom
# host keeps rom in data words 0 to 3, low half first, and temperature in word 4
# words 8 to 15 are scratchpad bytes, needs polynomial 0x8c in slot 1
.equ ROM 0
.equ TEMP 4
.equ PAD 8
.word PAD 0x50 0x05 0x4b 0x46 0x7f 0xff 0x0c 0x10
.equ SAMPLE 1800        # 30 us, when a bit is read and how long a 0 is held
.equ ANSWER 7200        # 120 us of presence
.equ LONG 18000         # 300 us low can only be a reset
.equ STILL 12           # 200 ns, a thread keeps shorter pulses out

        pin net0, low
        spawn clean
        spawn watch
        wire in=net1 ck=net1 out=uio0
        mode od lsb
        mov h, reset
        guard net0 high         # any wait below ends once a reset begins
idle:   do 16 { fall: }
        jmp idle
reset:  guard off
        do 1 { now: dz }
        do 1 { rise: }
        mov p, SAMPLE
        mov q, ANSWER
        do 1 { p: d0 ; q: dz }
        guard net0 high
        do 8 { fall: ; p: get }
        mov x, io
        mov z, ROM
        beq x, 0x33, tell
        beq x, 0x55, match
        beq x, 0xf0, search
        beq x, 0xcc, picked
        jmp idle

tell:   ld io, [z]
        do 16 { fall: put ; p: dz }
        add z, 1
        bne z, ROM+4, tell
        jmp picked

match:  do 16 { fall: ; p: get }
        mov x, io
        ld y, [z]
        sub x, y
        bne x, 0, idle
        add z, 1
        bne z, ROM+4, match
        jmp picked

search: ld y, [z]
        mov x, 16
bit:    mov io, y               # a bit, then its inverse
        do 1 { fall: put ; p: dz }
        xor io, y, 1
        do 1 { fall: put ; p: dz }
        do 1 { fall: ; p: get }
        xor q, io, y
        bset q, 0, idle         # controller wants devices with another bit
        shr y, 1
        dec x, bit
        add z, 1
        bne z, ROM+4, search

picked: do 8 { fall: ; p: get }
        mov x, io
        beq x, 0x44, take
        beq x, 0x4e, write
        bne x, 0xbe, idle
        mov x, 0                # crc
        mov y, 0
        mov z, PAD
read:   ld q, [z]
        mov io, q
        crc q, 8, slot1
        do 8 { fall: put ; p: dz }
        add z, 1
        bne z, PAD+8, read
        mov io, x
        do 8 { fall: put ; p: dz }
        jmp idle

take:   ld x, [TEMP]
        and y, x, 255
        st y, [PAD]
        shr x, 8
        st x, [PAD+1]
        jmp idle

write:  mov z, PAD+2
more:   do 8 { fall: ; p: get }
        mov x, io
        st x, [z]
        add z, 1
        bne z, PAD+5, more
        jmp idle

clean:  wire in=uio0 ck=uio0 out=net1
        mov p, STILL
        do 1 stream now { edge: ; p: dcopy }    # level a moment after each edge
        sync

watch:  wire ck=net1 out=net0
        mode inv_ck
        mov p, LONG
long:   do 1 { high: d1 ; fall: d0 }
        jmp long
