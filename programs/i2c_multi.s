# i2c controller for busses with other controllers, scl uio2, sda uio3
# queue 0 takes an address, plus 0x400 for a 10 bit one and 0x800 for smbus packet error check,
# then a count of bytes to write plus 256 times bytes to read, up to 32 each, then bytes to write
# queue 1 gives 0 and bytes read, or 1 for no answer, or 2 for a wrong check byte
# after losing arbitration it waits for a stop and tries again, LOST counts these
# packet error check needs polynomial 1 set to 0xe0
.equ HIGH 50            # clocks scl stays high, 19 for 1 MHz and 245 for 100 kHz
.equ DELAY 50           # clocks from scl falling to a change of sda, 19 and 110 for those
.equ HEAD 0
.equ WEND 1
.equ REND 2
.equ CRC 3
.equ RET 4
.equ BUSY 5
.equ LOST 6
.equ WBUF 16
.equ RBUF 64
.word BUSY 0 0

        spawn watch
        wire in=uio3 ck=uio2 out=uio3
        mode od sync                    # another controller ending scl high early moves our clock too
        mov p, HIGH
        mov q, DELAY
        do 1 { now: dz cz }
main:   pull x, 0
        st x, [HEAD]
        shr x, 11
        and x, 1
        pull y, 0
        shr z, y, 8
        beq z, 0, none
        add z, x                        # check byte is one more to read
none:   add z, RBUF
        st z, [REND]
        and y, 255
        add z, y, WBUF
        st z, [WEND]
        mov z, WBUF
        beq y, 0, open
fill:   pull x, 0
        st x, [z]
        add z, 1
        dec y, fill

open:   ld x, [BUSY]
        bne x, 0, open
        mov h, lost
        st zero, [CRC]
        do 1 { now: }
        do 1 { high: is1 ; high: is1 d0 }       # start
        do 1 { p: c0 }
        ld x, [WEND]
        bne x, WBUF, write
        ld x, [REND]
        beq x, RBUF, write
        ld x, [HEAD]
        bclr x, 10, read
write:  mov z, 0
        jal x, addr
        mov z, WBUF
        ld y, [HEAD]
        bclr y, 10, more
        and y, 255
        jal x, send
more:   ld y, [WEND]
        sub y, z
        beq y, 0, wrote
        ld y, [z]
        add z, 1
        jal x, send
        jmp more
wrote:  ld x, [REND]
        bne x, RBUF, again
        ld x, [HEAD]
        bclr x, 11, good
        ld y, [CRC]
        rev y, y, 8
        jal x, send
good:   mov y, 0
        jmp stop
