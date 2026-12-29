# a thread which keeps five words in its registers
        pull x, 0
        pull y, 0
        pull z, 0
        pull p, 0
        pull q, 0
stay:   jmp stay
