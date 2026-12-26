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

hunt:   wire in=uio0 ck=uio1 out=uio0
        mode lsb nrzi diff sync stuff=6
        mov h, end
        mov p, BIT
        mov q, BIT/2
        st zero, [my]
