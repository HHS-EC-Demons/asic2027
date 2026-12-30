# records uio0 to uio3 for a host, which reads words of our tape at 0x200
# a word in queue 0 marks this moment, and a 1 puts a pair of words on tape before that, so time goes on over a long silence
# once 511 changes came since a last mark, recording stops before one gets lost, and queue 1 gets a word
        mark ui0                # wires nobody moves
        spawn watch
next:   pull x, 0
        bclr x, 0, here
        mark ui0
here:   mark uio0
        jmp next

watch:  mov h, full
look:   rewind 128              # fails once a marked moment is gone
        rewind 128
        rewind 128
        rewind 128
        jmp look
full:   mark ui0
        push 1, x
        jmp look
