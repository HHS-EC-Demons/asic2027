# scan codes of an old ps/2 keyboard, set 2, become reports of a usb keyboard, and usb's led byte becomes command 0xed
# stands between ps2_host and usb_kbd, as keyboard.txt joins them, so no host has to take part
# queue 7 brings bytes of a keyboard and queue 6 takes bytes for it, queue 0 takes reports and queue 1 brings led bytes
.equ TABLE 432          # two usages a word for codes 0 to 0x7f, an even code in its low byte
.equ LIST 180           # a code and its usage, where codes behind e0 have bit 7 set
.equ MODS 496           # shift, control, alt and gui keys on both sides, a bit each
.equ KEYS 497           # usages of all other keys held down, in order, then 0
.equ MOST 14            # as many as this list holds
.equ GIVE 0x1000        # marks an led byte beside bytes of a keyboard
.equ CALM 0x1800        # no byte is on its way
.equ REST 6000          # clocks without an edge on its clock which say so, 100 us
# a page of its own
.equ FLAGS 0            # what came before a code, 0x80 e0, 0x100 f0 as a key goes up, 0x200 e1
.equ STEP 1             # what it owes us, 1 an answer to 0xed, 2 to lights, plus 4 for each time it asked again, 0x100 a byte once more
.equ LEDS 2             # its lights, plus 8 until it hears about them

.word TABLE 0x4200 0x3e00 0x3a3c 0x453b 0x4300 0x3f41 0x2b3d 0x0035
.word TABLE+8 0xe200 0x00e1 0x14e0 0x001e 0 0x161d 0x1a04 0x001f
.word TABLE+16 0x0600 0x071b 0x2108 0x0020 0x2c00 0x0919 0x1517 0x0022
.word TABLE+24 0x1100 0x0b05 0x1c0a 0x0023 0 0x0d10 0x2418 0x0025
.word TABLE+32 0x3600 0x0c0e 0x2712 0x0026 0x3700 0x0f38 0x1333 0x002d
.word TABLE+40 0 0x0034 0x2e2f 0 0xe539 0x3028 0x3100 0
.word TABLE+48 0x6400 0 0 0x002a 0x5900 0x5c00 0x005f 0
.word TABLE+56 0x6362 0x5d5a 0x605e 0x5329 0x5744 0x565b 0x6155 0x0047
.word LIST 0xf552 0xf251 0xeb50 0xf44f 0x94e4 0x91e6 0x9fe3 0xa7e7 0xaf65 0xf14c 0xf049
.word LIST+11 0xec4a 0xe94d 0xfd4b 0xfa4e 0xda58 0xca54 0xfc46 0xfe48 0x8340 0x8446 0
.word MODS 0  0 0 0 0 0 0 0 0 0 0 0 0 0 0 0

        st zero, [my+FLAGS]
        st zero, [my+STEP]
        st zero, [my+LEDS]
        pin net3, low
        spawn bytes
        spawn lights
        spawn give
        wire ck=net1            # its clock without spikes, from ps2_host
        mode limit

next:   ld x, [my+STEP]         # a command cuts a byte on its way, which then may get lost, so it goes out right behind a byte
        bne x, 0, read          # or while none comes, and only if nothing else is open
        ld y, [my+LEDS]
        blt y, 8, read
        and y, 7
        st y, [my+LEDS]
        mov x, 1
say:    st x, [my+STEP]
        ld y, [my+LEDS]
        and y, 7
        bclr x, 0, ask
        mov y, 0xed
ask:    push 6, y
read:   pull x, 5
        bge x, CALM, next
        bge x, GIVE, lamp
        bge x, 0x100, odd
        ld y, [my+STEP]
        and y, 0xff
        st y, [my+STEP]
        mov y, 0x100
        beq x, 0xf0, note
        mov y, 0x80
        beq x, 0xe0, note
        mov y, 0x200            # pause says e1 14 77 e1 f0 14 f0 77 at once, and nothing as it goes up
        beq x, 0xe1, note
        beq x, 0xfa, took
        beq x, 0xfe, again
        beq x, 0, anew          # it lost some codes
        bge x, 0x85, anew       # 0xaa, it has just started
        ld q, [my+FLAGS]
        st zero, [my+FLAGS]
        bclr q, 9, code
        beq x, 0x14, note
        bne x, 0x77, code
        mov x, 0xfe             # ctrl and pause say e0 7e, and both are one key
code:   and y, q, 0x80
        or x, y
        bge x, 0x80, far
        shr z, x, 1
        ld y, [z+TABLE]
        bclr x, 0, low
        shr y, 8
low:    and y, 255
        beq y, 0, next
have:   blt y, 0xe0, key
        mov p, 1
        shl p, y                # bit 0 to 7, from low 4 bits of a usage
        ld x, [MODS]
        or y, x, p
        bclr q, 8, down
        xor y, p
down:   st y, [MODS]
        xor x, y
        beq x, 0, next          # a repeat
new:    pin net3, high
        jmp next

far:    mov z, LIST
find:   ld y, [z]
        beq y, 0, next          # no key, such as a shift which print screen brings along
        add z, 1
        shr p, y, 8
        xor p, x
        bne p, 0, find
        and y, 255
        jmp have

key:    mov z, KEYS
seek:   ld x, [z]
        beq x, 0, fresh
        xor x, y
        beq x, 0, held
        add z, 1
        jmp seek
fresh:  bset q, 8, next         # goes up, and nobody saw it go down
        beq z, KEYS+MOST, next
        st y, [z]
        jmp new
held:   bclr q, 8, next         # a repeat
close:  ld x, [z+1]
        st x, [z]
        add z, 1
        bne x, 0, close
        jmp new

note:   ld x, [my+FLAGS]
        or x, y
        st x, [my+FLAGS]
        jmp next

odd:    beq x, 0x400, read      # a byte of ours went through
        bge x, 0x400, done      # nobody took it
        beq x, 0x200, anew      # it stopped halfway, as if somebody had pulled its plug
        ld x, [my+STEP]
        or x, 0x100
        st x, [my+STEP]
        mov y, 0xfe             # wrong parity, so it has to say this byte again
        jmp ask

anew:   st zero, [my+FLAGS]
        st zero, [my+STEP]
        ld y, [MODS]
        st zero, [MODS]
        mov z, KEYS
wipe:   ld x, [z]
        st zero, [z]
        or y, x
        add z, 1
        bne x, 0, wipe
        ld x, [my+LEDS]         # it has forgotten its lights
        or x, 8
        st x, [my+LEDS]
        beq y, 0, next
        jmp new

lamp:   shl y, x, 1             # num, caps and scroll lock are bits 0 to 2 in usb, and bits 1, 2 and 0 here
        and y, 6
        shr x, 2
        and x, 1
        or x, y
        or x, 8
        st x, [my+LEDS]
        mov q, REST
        mov h, calm
        do 1 { now: }
        do 1 { edge: }
        jmp read                # a byte comes, and lights go out behind it
calm:   mov x, CALM             # behind bytes which wait here
        push 5, x
        jmp read

took:   ld x, [my+STEP]
        bclr x, 0, done
        mov x, 2
        jmp say
again:  ld x, [my+STEP]
        beq x, 0, next
        add x, 4
        bclr x, 4, say          # a fourth time is too much
done:   st zero, [my+STEP]
        jmp next

bytes:  pull x, 7
        push 5, x
        jmp bytes

lights: pull x, 1
        or x, GIVE
        push 5, x
        jmp lights

give:   wire ck=net3
        mov p, 1
wake:   do 1 { high: }
        pin net3, low
        ld x, [MODS]
        st x, [my]
        st zero, [my+1]
        ld y, [KEYS+6]
        mov z, 0
copy:   mov x, 1                # more than six keys, and each place has to say so
        bne y, 0, full
        ld x, [z+KEYS]
full:   st x, [my+z+2]
        add z, 1
        blt z, 6, copy
        mov z, 0
send:   ld x, [my+z]            # a copy, since a full queue may hold us up
        push 0, x
        add z, 1
        blt z, 8, send
        jmp wake
