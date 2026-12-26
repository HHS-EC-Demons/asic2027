# usb low speed keyboard, d+ uio0, d- uio1, uo0 high turns on a 1.5k pull up to d-
# queue 0 takes reports of 8 bytes, one per word, queue 1 gives each led byte
# polynomial slot 0 must hold 0x14 for crc 5, slot 1 holds 0xa001 for crc 16 after reset
.equ BIT 40
.equ TURN 150           # from end of a packet to a driven j, one bit before an answer
.equ SYNC 0x80
.equ ACK 0xd2
.equ NAK 0x5a
.equ STALL 0x1e
.equ DATA1 0x4b
.equ SWAP 0x88          # turns data0 into data1 and back

# descriptors, one byte per word
.equ DEVICE 0
.equ CONFIG 18
.equ HID 36
.equ KEYS 52
.equ NIL 115
.word DEVICE 0x12 1 0x10 1 0 0 0 8 0x09 0x12 1 0 0 1 0 0 0 1
.word CONFIG 9 2 34 0 1 1 0 0xa0 50  9 4 0 0 1 3 1 1 0
.word HID 9 0x21 0x11 1 0 1 0x22 63 0  7 5 0x81 3 8 0 10
.word KEYS 5 1 9 6 0xa1 1 5 7 0x19 0xe0 0x29 0xe7 0x15 0 0x25 1 0x75 1 0x95 8 0x81 2
.word KEYS+22 0x95 1 0x75 8 0x81 1 0x95 5 0x75 1 5 8 0x19 1 0x29 5 0x91 2 0x95 1 0x75 3 0x91 1
.word KEYS+46 0x95 6 0x75 8 0x15 0 0x25 0x65 5 7 0x19 0 0x29 0x65 0x81 0 0xc0
.word NIL 0 0

# state, some words sit where queues 2 to 7 are not used
.equ ADDR 160
.equ NEXT 161           # address to use once this transfer ends
.equ CONF 162
.equ FAILS 163          # not 0 answers stall
.equ FROM 164           # what endpoint 0 sends next
.equ LEFT 165
.equ PID0 166
.equ PID1 167
.equ WAIT 168           # endpoint plus 1 that wants an ack
.equ WANT 169           # 1 while setup data is due, 2 for other data
.equ PIDO 170           # next pid for data coming in
.equ FULL 171           # not 0 while a report waits
.equ REPORT 172

        jal y, clear
        pin uo0, high
        spawn feed
        spawn bus

hunt:   wire in=uio0 ck=uio1 out=uio0
        mode lsb nrzi diff sync stuff=6
        mov h, end
        mov p, BIT
        mov q, BIT/2
        st zero, [my]
        mov z, 0
        do 1 { fall: ; q: get }
        mov y, io
seek:   do 1 { p: get ispair }  # first 1 ends sync
        mov y, io
        beq y, 0, seek
        do 8 stream { p: get ispair }
        mov y, io
        st y, [my]
        mov x, 0xffff
byte:   mov y, io               # end of packet leaves from here
        add z, 1
        st y, [my+z]
        crc y, 8, slot1
        blt z, 12, byte
        idle                    # too long to be a packet

end:    mode limit
        mov q, 300
        mov h, rest
        do 1 { rise: }          # j again, or a reset
        ld q, [WANT]
        st zero, [WANT]
        ld y, [my]
        shr p, y, 4
        xor p, y
        and p, 15
        bne p, 15, hunt
        and y, 15
        beq y, 3, data
        beq y, 11, data
        beq y, 2, acked
        bne z, 2, hunt
        mov x, 31
        ld p, [my+1]
        crc p, 8
        ld q, [my+2]
        crc q, 8
        bne x, 6, hunt
        shl q, 8
        or p, q
        and q, p, 127
        ld x, [ADDR]
        xor q, x
        bne q, 0, other
        shr p, 7
        and p, 15
        st zero, [WAIT]
        beq y, 9, give
        bne p, 0, hunt
        mov q, 1
        beq y, 13, soon
        bne y, 1, hunt
        mov q, 2
soon:   st q, [WANT]
        jmp hunt
other:  st zero, [WAIT]         # next ack is for somebody else
        jmp hunt

give:   beq p, 1, give1
        bne p, 0, hunt
        mov y, STALL
        ld p, [FAILS]
        bne p, 0, shake
        ld y, [PID0]
        ld z, [FROM]
        ld q, [LEFT]
        mov p, 1
        blt q, 9, send
        mov q, 8
        jmp send
give1:  mov y, NAK
        ld p, [FULL]
        beq p, 0, shake
        ld y, [PID1]
        mov z, REPORT
        mov q, 8
        mov p, 2

send:   st p, [WAIT]            # y is a pid, z and q say which bytes
        jal x, start
        mov x, 0xffff
        beq q, 0, sum
next:   ld y, [z]
        mov io, y
        crc y, 8, slot1
        add z, 1
        dec q, next
sum:    xor x, 0xffff
        mov io, x
        shr x, 8
        mov io, x
finish: do 2 { p: d0 c0 }
        do 1 { p: d0 c1 }
        do 1 { p: dz cz }
        jmp hunt

shake:  jal x, start
        jmp finish

start:  mode lsb nrzi diff stuff=6
        mov p, TURN
        do 1 { p: d0 c1 }
        mov p, BIT
        mov io, SYNC
        do 8 stream { p: put }
        mov io, y
        jr x

data:   xor x, 0xb001
        bne x, 0, hunt
        beq q, 0, hunt
        mov y, ACK
        beq q, 1, take
        ld p, [FAILS]
        beq p, 0, take
        mov y, STALL            # data of a request it does not know
        jmp shake
take:   jal x, start
        beq q, 1, setup
        ld q, [my]
        and q, 15
        ld x, [PIDO]
        and x, 15
        xor q, x
        bne q, 0, finish        # seen before
        ld x, [PIDO]
        xor x, SWAP
        st x, [PIDO]
        blt z, 3, finish
        ld y, [my+1]
        push 1, y
        jmp finish

acked:  ld y, [WAIT]
        st zero, [WAIT]
        beq y, 0, hunt
        beq y, 2, gone
        ld y, [PID0]
        xor y, SWAP
        st y, [PID0]
        ld y, [NEXT]
        st y, [ADDR]
        ld y, [FROM]
        add y, 8
        st y, [FROM]
        ld y, [LEFT]
        sub y, 8
        bclr y, 15, some
        mov y, 0
some:   st y, [LEFT]
        jmp hunt
gone:   ld y, [PID1]
        xor y, SWAP
        st y, [PID1]
        st zero, [FULL]
        jmp hunt

setup:  mov y, DATA1
        st y, [PID0]
        st y, [PIDO]
        st y, [FAILS]
        st zero, [LEFT]
        ld y, [my+1]
        ld z, [my+2]
        shl z, 8
        or y, z
        beq y, 0x0680, desc
        beq y, 0x0681, desc
        beq y, 0x0500, addr
        beq y, 0x0900, conf
        beq y, 0x0921, good     # report, protocol and idle need no action
        beq y, 0x0a21, good
        beq y, 0x0b21, good
        mov z, NIL
        mov q, 2
        beq y, 0x0080, size     # status
        beq y, 0x0081, size
        beq y, 0x0082, size
        mov z, CONF
        mov q, 1
        beq y, 0x0880, size
        jmp finish
desc:   ld y, [my+4]
        mov z, DEVICE
        mov q, 18
        beq y, 1, size
        mov z, CONFIG
        mov q, 34
        beq y, 2, size
        mov z, HID
        mov q, 9
        beq y, 0x21, size
        mov z, KEYS
        mov q, 63
        bne y, 0x22, finish
size:   st z, [FROM]
        ld y, [my+8]            # host may want less
        bne y, 0, all
        ld y, [my+7]
        sub x, y, q
        bclr x, 15, all
        mov q, y
all:    st q, [LEFT]
good:   st zero, [FAILS]
        jmp finish
addr:   ld y, [my+3]
        st y, [NEXT]
        jmp good
conf:   ld y, [my+3]
        st y, [CONF]
        mov y, 0xc3
        st y, [PID1]
        jmp good

rest:   mode
        do 1 { now: }
        do 1 { high: }
        jmp hunt

bus:    mov h, bus
        guard uio0 high
        wire ck=uio1
        mode inv_ck
        mov p, 180
        do 1 { now: }
        do 1 { high: }          # both wires low for 3 us are a reset
        guard off
        jal y, clear
        mode
        do 1 { high: }
        jmp bus

clear:  st zero, [ADDR]
        st zero, [NEXT]
        st zero, [CONF]
        st zero, [WAIT]
        st zero, [WANT]
        st zero, [LEFT]
        st zero, [FAILS]
        mov x, 0xc3
        st x, [PID1]
        jr y

feed:   mov z, 0
        st zero, [FULL]
key:    pull x, 0
        st x, [z+REPORT]
        add z, 1
        blt z, 8, key
        mov x, 1
        st x, [FULL]
full:   ld x, [FULL]            # until host has it
        bne x, 0, full
        jmp feed
