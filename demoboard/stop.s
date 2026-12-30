# threads which never end by themselves, and one which first calls its host
        jmp run
call:   irq
run:    jmp run
