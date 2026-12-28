
# lets a burst be longer than a queue, since words pushed to queue 2 reach queue 1 through memory
# a listener starts this with spawn deep, and uses no private page and no queue above 2
.equ HEAD 0             # place for next word
.equ TAIL 1             # place of next word a host gets
.equ RING 176           # up to 335 words

deep:   mode
        mov z, RING
        st z, [HEAD]
        st z, [TAIL]
        spawn tell
stow:   pull x, 2
        st x, [z]
        add z, 1
        and z, 511
        bne z, 0, room
        mov z, RING
room:   ld q, [TAIL]
        sub q, z
        beq q, 0, room          # full, so queue 2 fills as well
        st z, [HEAD]
        jmp stow

tell:   ld y, [HEAD]
        sub y, z
        beq y, 0, tell
        ld x, [z]
        push 1, x
        add z, 1
        and z, 511
        bne z, 0, told
        mov z, RING
told:   st z, [TAIL]
        jmp tell
