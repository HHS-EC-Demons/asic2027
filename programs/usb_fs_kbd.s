# usb full speed keyboard, d+ uio0, d- uio1, 5 clocks per bit, uo0 high turns on a 1.5k pull up to d+
# queue 0 takes reports of 8 bytes, one per word, queue 1 gives each led byte
# polynomial slot 0 must hold 0x14 for crc 5, slot 1 holds 0xa001 for crc 16 after reset
.equ IDLE 8             # mode lsb
.equ RX 8+16+32+128+6*512  # mode lsb nrzi diff sync stuff=6, where diff is for an answer
.equ TX 8+16+32+6*512   # mode lsb nrzi diff stuff=6
.equ LEAD 33            # from both wires low to an answer, about 6 bits after they rest
.equ SYNC 0x80
.equ OUT 0xe1
.equ IN 0x69
.equ SETUP 0x2d
.equ ACK 0xd2
.equ NAK 0x5a
.equ STALL 0x1e
.equ DATA0 0xc3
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

# state, in words of queues 2 and 3, pairs are for endpoints 0 and 1
.equ PIDS 160           # of next data out
.equ COUNTS 162         # its bytes
.equ FROMS 164          # where they are
.equ READY 166          # 1 sends data, else a pid to answer with
.equ CHECK 168          # last byte of a token to this endpoint
.equ ADDR 170
.equ NEXT 171           # address to use once this transfer ends
.equ CONF 172
.equ LEFT 173           # bytes endpoint 0 still owes
.equ PIDO 174           # next pid for data coming in
.equ ANSWER 175         # to data coming in
.equ WANT 176           # 1 while setup data is due, 2 for other data
.equ WAIT 177           # endpoint plus 1 that wants an ack
.equ HEARD 178          # pid of last data
.equ SIZE 179           # 12 less its bytes with crc
.equ REPORT 180
.equ BUF 220            # its first byte, others go down from here

        jal y, clear
        pin uo0, high
        spawn brain
        spawn feed
        spawn bus
        wire in=uio0 ck=uio1 out=uio0
        do 1 { now: dz cz }

again:  mov mode, IDLE          # a packet may start 2 bits after wires rest
        do 1 { rise: }          # d- rises at bits 0, 2, 4 and 6 of a sync
        mov q, 2
        mov p, 21               # from bit 4 to middle of a first pid bit
        mov h, again
        do 1 { rise: ; now: get }       # bit 2 is gone by now, so this is bit 4, a k like bit 7
hunted: mov z, io
        mov mode, RX            # bit 7 begins without an edge
        do 8 stream { p: get ispair }
        mov p, 5
        bne y, 0, pid           # now there is time for a last packet, 0 was a token to this device
        st x, [WANT]
        mov y, 1
pid:    mov y, io
        beq y, ACK, ack
        beq y, IN, asked
        beq y, OUT, told
        beq y, SETUP, setup
        beq y, DATA0, data
        beq y, DATA1, data
        jmp skip

long:   mov y, 1                # more bytes than its kind may have
wrong:  mov h, again
skip:   mov z, io               # end of packet leaves for h
        jmp skip

ack:    push 4, y               # a next packet is close, so brain does all else
        mov y, io
        jmp long

asked:  ld z, [ADDR]
        mov x, 0
        st zero, [WANT]
        st zero, [WAIT]
        mov y, io
        xor y, z
        beq y, 0, mine
        bne y, 0x80, skip
        mov x, 1
mine:   mov z, x
        ld y, [z+READY]
        ld z, [z+CHECK]
        mov h, give
        beq y, 1, last
        mov h, shake
        mov x, y
last:   mov y, io
        xor y, z
        bne y, 0, wrong
        mov y, io
        jmp long

setup:  mov x, 1
        jmp token
told:   mov x, 2
token:  ld z, [ADDR]
        st zero, [WAIT]
        st zero, [WANT]
        mov y, io
        xor y, z
        bne y, 0, skip
        ld z, [CHECK]
        jmp last

data:   st y, [HEARD]
        st zero, [WAIT]
        ld y, [WANT]
        beq y, 0, skip
        mov h, whole
        mov x, 0xffff
        mov z, 12
bytes:  mov y, io
        crc y, 8, slot1
        st y, [z+BUF-12]
        dec z, bytes
        jmp long
whole:  xor x, 0xb001
        bne x, 0, bad
        mov io, SYNC
        mov p, LEAD
        do 8 stream { p: put }
        mov p, 5
        mov mode, TX            # before our own edges move timing
        mov x, ACK
        ld y, [WANT]
        beq y, 1, takes
        ld x, [ANSWER]
takes:  mov io, x
        st z, [SIZE]
        st zero, [WANT]
        bne x, ACK, finish
        push 4, y
        bne y, 1, finish
        mov x, NAK              # until brain knows better
        st x, [READY]
        st x, [ANSWER]
        jmp finish

bad:    mov y, 1
        jmp again

shake:  mov mode, TX            # answer with pid x
        mov io, SYNC
        mov p, LEAD
        do 8 stream { p: put }
        mov p, 5
        mov io, x
        jmp finish

give:   mov mode, TX            # send data of endpoint x
        mov io, SYNC
        mov p, LEAD
        do 8 stream { p: put }
        mov p, 5
        mov z, x
        ld y, [z+PIDS]
        mov io, y
        add x, 1
        st x, [WAIT]
        mov x, 0xffff
        ld q, [z+COUNTS]
        ld z, [z+FROMS]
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
finish: mov y, 1
        mov q, 10
        do 1 { p: d0 c0 }
        mov mode, IDLE
        do 1 { q: d1 c0 }
        do 1 { now: dz cz ; rise: }     # an ack may come soon, so no jump until bit 4
        mov q, 2
        mov p, 21
        mov h, again
        do 1 { rise: ; now: get }
        jmp hunted

# all that may take longer, 1 is a setup, 2 is other data, or else an ack
brain:  pull x, 4
        beq x, 1, order
        beq x, 2, light
        ld x, [WAIT]
        st zero, [WAIT]
        beq x, 0, brain
        beq x, 2, taken
        ld y, [PIDS]
        xor y, SWAP
        st y, [PIDS]
        ld y, [FROMS]
        add y, 8
        st y, [FROMS]
        ld y, [LEFT]
        sub y, 8
        bclr y, 15, some
        mov y, 0
some:   st y, [LEFT]
        jal q, part
        ld y, [NEXT]
        st y, [ADDR]
        jal q, checks
        jmp brain
taken:  mov y, NAK
        st y, [READY+1]
        ld y, [PIDS+1]
        xor y, SWAP
        st y, [PIDS+1]
        jmp brain
light:  ld y, [HEARD]
        ld z, [PIDO]
        xor y, z
        bne y, 0, brain         # seen before
        xor z, SWAP
        st z, [PIDO]
        ld y, [SIZE]
        bge y, 10, brain
        ld y, [BUF]
        push 1, y
        jmp brain

part:   blt y, 9, fits          # next packet has up to 8 of y bytes
        mov y, 8
fits:   st y, [COUNTS]
        jr q

order:  mov y, DATA1
        st y, [PIDS]
        st y, [PIDO]
        st zero, [LEFT]
        ld y, [BUF]
        ld z, [BUF-1]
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
no:     mov y, STALL
        st y, [READY]
        st y, [ANSWER]
        jmp brain
desc:   ld y, [BUF-3]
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
        bne y, 0x22, no
size:   st z, [FROMS]
        ld y, [BUF-7]           # host may want less
        bne y, 0, all
        ld y, [BUF-6]
        sub x, y, q
        bclr x, 15, all
        mov q, y
all:    st q, [LEFT]
good:   ld y, [LEFT]
        jal q, part
        mov y, ACK
        st y, [ANSWER]
        mov y, 1
        st y, [READY]
        jmp brain
addr:   ld y, [BUF-2]
        st y, [NEXT]
        jmp good
conf:   ld y, [BUF-2]
        st y, [CONF]
        mov y, DATA0
        st y, [PIDS+1]
        jmp good

bus:    wire ck=uio0
        mode inv_ck
        mov p, 150
        do 1 { now: }
        do 1 { high: }          # d+ low for 2.5 us is a reset
        jal y, clear
        mode
        do 1 { high: }
        jmp bus

clear:  st zero, [ADDR]
        st zero, [NEXT]
        st zero, [CONF]
        st zero, [WAIT]
        st zero, [WANT]
        mov x, NAK
        st x, [READY]
        st x, [READY+1]
        st x, [ANSWER]
        mov x, DATA0
        st x, [PIDS+1]
        mov x, 8
        st x, [COUNTS+1]
        mov x, REPORT
        st x, [FROMS+1]
        jal q, checks
        jr y

checks: ld z, [ADDR]            # crc 5 of tokens to both endpoints
        mov p, q
        jal q, check
        st x, [CHECK]
        ld z, [ADDR]
        or z, 0x80
        jal q, check
        st x, [CHECK+1]
        jr p
check:  mov x, 31
        crc z, 8
        crc zero, 1
        crc zero, 1
        crc zero, 1
        xor x, 31
        shl x, 3
        jr q

feed:   mov z, 0
key:    pull x, 0
        st x, [z+REPORT]
        add z, 1
        blt z, 8, key
        mov x, 1
        st x, [READY+1]
        mov p, 300
held:   do 1 { now: }           # until host has it
        do 1 { p: }
        ld x, [READY+1]
        beq x, 1, held
        jmp feed
