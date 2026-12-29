# spi target with one data wire whose answers come from a host, mode 3, sdio uio1, sck uio3
# queue 2 takes a word for each byte, 0x100 hears one and anything below is an answer, queue 3 gives each byte heard
.equ HOLD 30            # an answer stays for 0.5 us after its last rise

        wire in=uio1 ck=uio3 out=uio1
        do 1 { now: dz }
        mov p, HOLD
byte:   pull y, 2
        bset y, 8, hear
        mov io, y
        do 8 { fall: put ; rise: }
        do 1 { p: dz }
        jmp byte
hear:   do 8 { fall: ; rise: get }
        push 3, io
        jmp byte
