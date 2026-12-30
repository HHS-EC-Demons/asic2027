# infrared receiver part, hears a carrier on ui0 and holds uio0 low while it is there
.equ GONE 2400          # 40 us, more than a cycle of a 30 kHz carrier

        wire in=ui0 ck=ui0 out=uio0
        mov q, GONE
        mov h, dark
dark:   mode
        do 1 { now: d1 }
        do 1 { rise: d0 }
        mode limit
light:  do 1 { rise: }
        jmp light
