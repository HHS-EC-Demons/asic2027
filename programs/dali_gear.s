# dali control gear at short address ADDR, bus drive uo0, bus level ui0, both high when idle
# keeps its light level at data word 0, answers level and presence queries
# queue 1 gives every other command for this gear, as a whole 16 bit frame
.equ TE 25000           # half a bit, 416.7 us
.equ ADDR 5

        wire in=ui0 ck=ui0 out=uo0
        mov p, TE
        mov q, TE*3/2
        do 1 { now: d1 }
        mov x, 254
        st x, [0]
hunt:   idle
        mode inv_in
        mov h, hunt
        do 1 { fall: }
        mode inv_in limit
        do 1 { edge: }          # middle of start bit
        do 16 { q: ; edge: get }        # level just before each middle is inverse of a bit
        do 1 { q: }
        do 3 { p: is0 }         # inverted, so two quiet stop bits
        mov x, io
        shr y, x, 9
        beq y, 0x7f, mine       # broadcast
        bne y, ADDR, hunt
mine:   and y, x, 0xff
        bset x, 8, command
        beq y, 255, hunt        # stop fading, nothing to do
level:  st y, [0]
        jmp hunt
command: beq y, 0, level        # off
        mov z, 254
        beq y, 5, recall        # maximum
        mov z, 0xff             # yes
        beq y, 0x91, answer
        ld z, [0]
        beq y, 0xa0, answer
        push 1, x
        jmp hunt
recall: st z, [0]
        jmp hunt
answer: do 14 { p: }            # wait about 6 ms
        mode                    # high bit first
        mov io, z
        do 1 { p: d0 ; p: d1 }
        do 8 { p: putn ; p: put }
        do 5 { p: d1 }
        jmp hunt
