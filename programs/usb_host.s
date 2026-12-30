# usb low speed host, d+ uio0, d- uio1, both with 15k to ground outside
# resets and sets up whatever low speed device shows up, then polls its endpoint 1
# queue 1 gives bytes read, then 0x100 after each setup step or 0x200 after each report,
#   and 0x300 when a device goes away or fails, after which it starts over
# polynomial slot 0 must hold 0x14 for crc 5, slot 1 holds 0xa001 for crc 16 after reset
.equ BIT 40
.equ TURN 100           # from end of a packet to a driven j, one bit before next packet
.equ ATTACH 60000       # clocks d- stays high before a reset
.equ RESET 11           # ms of reset, devices may need 10, then ms of rest after it
.equ REST 10
.equ EVERY 8            # ms between polls
.equ FRAME 60000        # clocks in 1 ms
.equ OUT 0xe1
.equ IN 0x69
.equ SETUP 0x2d
.equ DATA0 0xc3
.equ DATA1 0x4b
.equ ACK 0xd2

.equ STEPS 0            # each is one setup packet, first word holds type and request
.word STEPS 0x0680 0x0100 0 8   0x0500 5 0 0   0x0680 0x0100 0 18
.word STEPS+12 0x0680 0x0200 0 255   0x0900 1 0 0   0x0b21 0 0 0   0x0a21 0 0 0
.equ SPARE 20           # a device may refuse set protocol and set idle by a stall
.equ LAST 28            # end of steps

.equ TARGET 160         # address, plus endpoint times 128
.equ PID 161            # data pid for next packet out
.equ WANT 162           # data pid wanted next
.equ PTR 163
.equ WORDS 164
.equ LEFT 165
.equ STEP 166
.equ TRIES 167
.equ BEAT 168           # when this frame started
.equ LINK 169
.equ LINK2 170

begin:  mov h, begin
        wire in=uio0 ck=uio1 out=uio0
        mode
        mov p, ATTACH
        do 1 { now: dz cz }
        do 1 { high: }          # device pulls d- up
        mov p, FRAME
        mov x, RESET
        do 1 { now: d0 c0 }
hold:   do 1 { p: }
        dec x, hold
        mov p, BIT
        do 1 { now: d0 c1 }
        do 1 { p: dz cz }
        mov x, now
        st x, [BEAT]
        st zero, [TARGET]
        st zero, [STEP]
        mov z, REST
        jal p, rest

step:   ld z, [STEP]
        beq z, LAST, polls
        jal p, control
        ld z, [STEP]
        beq y, 0, went
        bne y, 2, gone
        blt z, SPARE, gone
went:   mov y, 0x100
        push 1, y
        add y, z, 4
        st y, [STEP]
        ld y, [z+STEPS]
        bne y, 0x0500, step
        ld y, [z+STEPS+1]       # an address holds after its transfer
        st y, [TARGET]
        mov z, 2
        jal p, rest
        jmp step

polls:  ld y, [TARGET]
        or y, 128
        st y, [TARGET]
        mov y, DATA0
        st y, [WANT]
        mov y, 3
        st y, [TRIES]
poll:   mov z, EVERY
        jal p, rest
        mov y, IN
        jal p, once
        beq y, 1, poll          # nothing new
        beq y, 2, gone
        beq y, 3, miss
        mov y, 3
        st y, [TRIES]
        beq z, 0, poll
        mov y, 0x200
        push 1, y
        jmp poll
miss:   ld y, [TRIES]
        sub y, 1
        st y, [TRIES]
        bne y, 0, poll
gone:   mov y, 0x300
        push 1, y
        jmp begin

# control transfer for step z, y ends 0 if it worked
control: st p, [LINK]
        st z, [PTR]             # steps start at word 0
        mov y, 4
        st y, [WORDS]
        mov y, DATA0
        st y, [PID]
        mov y, SETUP
        jal p, sure
        bne y, 0, back
        mov y, DATA1
        st y, [PID]
        st y, [WANT]
        ld z, [PTR]
        ld x, [z+3]
        beq x, 0, status
        st x, [LEFT]
more:   mov y, IN
        jal p, sure
        bne y, 0, back
        blt z, 8, close         # a short packet ends data
        ld x, [LEFT]
        sub x, 8
        st x, [LEFT]
        beq x, 0, close
        bclr x, 15, more
close:  st zero, [WORDS]
        mov y, OUT
        jmp final
status: mov y, IN
final:  jal p, sure
back:   ld p, [LINK]
        jr p

# repeats token y while it is refused, and up to 3 times if it fails
sure:   st p, [my+15]
        mov x, 3
        st x, [TRIES]
again:  jal p, once
        bne y, 1, heard
        ld y, [my+13]
        jmp again
heard:  bne y, 3, enough
        ld x, [TRIES]
        sub x, 1
        st x, [TRIES]
        ld y, [my+13]
        bne x, 0, again
        mov y, 3
enough: ld p, [my+15]
        jr p

# one transaction for token y, y ends 0 done, 1 refused, 2 stalled, 3 failed, z counts bytes read
once:   st p, [my+14]
        st y, [my+13]
        jal x, beat
        ld z, [TARGET]
        mov x, 31
        crc z, 8
        shr q, z, 8
        crc q, 1
        shr q, 1
        crc q, 1
        shr q, 1
        crc q, 1
        xor x, 31
        shl x, 11
        or z, x
        ld y, [my+13]
        do 1 { now: }
        jal x, start
        mov io, z
        shr z, 8
        mov io, z
        jal x, finish
        ld y, [my+13]
        beq y, IN, reply
        ld y, [PID]
        jal x, start
        mov x, 0xffff
        ld z, [PTR]
        ld q, [WORDS]
        beq q, 0, sum
next:   ld y, [z]
        mov io, y
        crc y, 8, slot1
        shr y, 8
        mov io, y
        crc y, 8, slot1
        add z, 1
        dec q, next
sum:    xor x, 0xffff
        mov io, x
        shr x, 8
        mov io, x
        jal x, finish

reply:  mode limit              # at most 18 bit times for an answer
        mov q, 640
        mov h, fail
        do 1 { fall: }
        mode lsb nrzi diff sync stuff=6
        mov q, BIT/2
        mov p, BIT+BIT/2
        mov h, end
        do 1 { p: get }
        mov p, BIT
        mov y, io
        mov z, 0
        st zero, [my]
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
        idle

end:    mode limit
        mov q, 300
        mov h, fail
        do 1 { rise: }
        ld y, [my]
        shr p, y, 4
        xor p, y
        and p, 15
        bne p, 15, fail
        and y, 15
        beq y, 3, data
        beq y, 11, data
        mov x, y
        mov y, 1
        beq x, 10, leave        # nak
        mov y, 2
        beq x, 14, leave        # stall
        mov y, 0
        beq x, 2, leave         # ack
fail:   mov y, 3
leave:  ld p, [my+14]
        jr p

data:   xor x, 0xb001
        bne x, 0, fail
        st z, [my+12]
        mov y, ACK
        jal x, start
        jal x, finish
        ld x, [my]
        ld z, [WANT]
        xor x, z
        bne x, 0, fail          # a repeat, our last ack got lost
        xor z, 0x88
        st z, [WANT]
        mov z, 1
        ld q, [my+12]
        sub q, 2
        beq q, 0, none
hand:   ld y, [my+z]
        push 1, y
        add z, 1
        dec q, hand
none:   sub z, 1
        mov y, 0
        jmp leave

start:  mode lsb nrzi diff stuff=6
        mov p, TURN
        do 1 { p: d0 c1 }
        mov p, BIT
        mov io, 0x80
        do 8 stream { p: put }
        mov io, y
        jr x

finish: do 2 { p: d0 c0 }
        do 1 { p: d0 c1 }
        do 1 { p: dz cz }
        jr x

# leaves room for a transaction in this frame, or sends its keep alive first
beat:   ld y, [BEAT]
        sub y, now, y
        shr y, 3
        blt y, 45000/8, on
mark:   ld y, [BEAT]
        sub y, now, y
        mov p, FRAME
        sub p, y
        mode
        do 1 { now: }
        do 1 { p: d0 c0 }
        mov p, 2*BIT
        do 1 { p: d0 c1 }
        mov p, BIT
        do 1 { p: dz cz }
        ld y, [BEAT]
        add y, FRAME
        st y, [BEAT]
on:     jr x

rest:   st p, [LINK2]           # z frames without a transaction
empty:  jal x, mark
        dec z, empty
        ld p, [LINK2]
        jr p
