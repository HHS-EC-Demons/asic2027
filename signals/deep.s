
# lets a burst be longer than a queue, since words pushed to queue 2 go to memory first
# a listener starts this with spawn deep, and uses no private page and no queue above 2
# tell comes from deep_words.s or deep_bytes.s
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
        st z, [HEAD]
        pull x, 2
        st x, [z]
        add z, 1
        and z, 511
        bne z, 0, room
        mov z, RING
room:   ld q, [TAIL]
        sub q, z
        blt q, 2, room          # full, so queue 2 fills as well
        st z, [HEAD]
        jmp stow
