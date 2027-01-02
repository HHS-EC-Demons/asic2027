# Assembler

`tools/asm.py` turns text into words for our chip and needs nothing but Python. You write a program, run this program in a test beside a model of an outside part, then load equal words into a chip.

## A first program

A UART wire rests high, and each byte is a low start bit, 8 bits with bit 0 first, then a high stop bit.

```
.equ BIT 521                    # clocks, so 115,200 baud at 60 MHz

        wire in=ui0 ck=ui0      # levels and edges come from one pad
        mode lsb
        mov p, BIT
        mov q, BIT/2
        mov h, loop             # a false claim leads here, so a bad stop bit drops this byte
loop:   do 1 { fall: ; q: is0 } # a start bit is still low in its middle
        do 8 { p: get }
        do 1 { p: is1 }
        push 1, io
        jmp loop
```

A `do` line is a burst, so each event fires on an exact clock while 13 other threads compute. Here `p: get` reads a bit `p` clocks after a last event, `do 8` does so 8 times, and `is0` and `is1` claim a level. A next line runs once a burst has ended, and only `do 8 stream` lets a thread go on beside its burst. `push 1, io` hands a byte to a host through queue 1.

This is `programs/uart_rx.s`. You can also change and run programs at https://asic2027.netlify.app/lab.html#view=programs without any install, where this one hears a UART.

## Test

A test plays whatever our chip talks to. This one sends a letter.

```
import cocotb
from chip import fresh
from pulse import us

@cocotb.test()
async def letter(dut):
    c = await fresh(dut)
    await c.run("uart_rx")
    for level in 0, 1, 0, 0, 0, 0, 0, 1, 0, 1:  # start bit, 0x41 from bit 0 on, stop bit
        c.set_ui(0, level)
        await us(8.68)
    assert await c.drain(1, 1) == [0x41]
```

Save this as `test/test_letter.py`, install what our [tour](tour.md) says and run `cd test && make -B COCOTB_TEST_MODULES=test_letter`. A test finds a program by name, so a new pair of files needs no other change.

| Call | Effect |
|---|---|
| `await c.run("uart_rx", BIT=260)` | start a program with another constant |
| `c.set_uio(3, 0)` `c.uio_level(3)` `c.uo(0)` | drive or read a pad, where each is high after `fresh` |
| `await c.push(0, [65])` `await c.drain(1, 2)` | write a queue, or wait for 2 words from one, where a word takes about 4 us |
| `(await c.status())["late"]` | one bit for each slot with a late event |
| `out = trace_uo(c, 0)` `out.pulses(1)` | start and length of each high pulse in us, from `test/pulse.py` |
| `Line(c, 3)` | also from there, a wire with a pull up on `uio3`, for a pad which our chip both drives and reads |

## A first guess

Nobody tells this program a rate, so four copies of one thread try one each. A copy whose claim is false ends on that clock, and no copy reaches a pin or a queue before one is left.

```
.equ RATES 0
.word RATES 65 130 260 521      # clocks of a bit, 921,600 to 115,200 baud

        wire in=ui0 ck=ui0
        mode lsb
        mov h, start            # a last copy goes on here if its claim fails too
start:  fork 4                  # now x is 0, 1, 2 or 3
        mov z, x
        ld p, [z+RATES]
        shr q, p, 1
loop:   do 1 { fall: ; q: is0 }
        do 8 { p: get }
        do 1 { p: is1 }
        mov x, io
        bclr stat, 4, loop      # bit 4 is set once no rival is left
        push 1, p
        push 1, x
        jmp loop
```

| To copy from | Shows |
|---|---|
| `uart_guess.s` | this guess, with bytes kept at `[my+z]` until one copy is left |
| `dshot_rx.s` | a guess on noisy wires, where a bad frame ends a copy but no listener |
| `identify.s` | 124 guesses in 11 rounds over one recording, since a chip has 14 slots |
| `spi_regs.s` | a select wire which may end a frame |
| `onewire_device.s` | one wire in both directions |
| `ws2812_tx.s` | three edges for each bit, from two threads |
| `sdq_device.s` | lengths of pulses, and a CRC |

## Lines

| Text | Meaning |
|---|---|
| `ready:` | a name for an address in program memory |
| `.equ HALF 60` | a name for a number, given above any use |
| `.word RATES 65 130` | words of data memory from address `RATES` on, split by spaces, where `RATES` needs an `.equ` |
| `clean net0, uio2, 4` | a thread more, which copies `uio2` to `net0` 4 clocks after each edge, so a pulse of up to 4 clocks stays out |
| `0x41` `HALF*2+1` `4\|1<<5` | a number, made with names, labels and `+ - * / % << >> & \| ^ ~` |
| `[RATES]` `[z+RATES]` | shared memory, where `z` adds an index |
| `[my+2]` `[my+z]` | a private page of 16 words |
| `.program uart_tx` | from here on comes another program with this name, and all names in it are its own |

Each instruction is in [isa.md](isa.md).

`python3 tools/asm.py programs/nine.s` prints 32 bits for each instruction from address 0 on, then a line such as `@001 0041` for each data word, then `>00a` for a start of each `.program`, and one more name writes all to a file. [info.md](info.md) says how a host loads these.

## Several programs at once

A plan names one program a line, then any wire, queue or constant it should change. This one sends and receives over a UART while our chip also answers as an I2C part with 16 registers.

```
uart_tx
uart_rx   ui0=ui2
i2c_regs  uio2=uio0 uio3=uio1
```

`python3 tools/join.py plan.txt chip.s` prints what each program takes and writes one text with all three, each behind a line such as `.program uart_rx` and with its changes made, which `tools/asm.py` takes as it is. With `chip.hex` in place of `chip.s` you get words for a host. If two programs drive one wire, use one queue or keep one data word, no file is written and an error names a change which helps.

```
joining stopped, uart_tx and ws2812_tx both drive uo0, write uo0=uo1 behind ws2812_tx
```

A new thread takes a lowest free slot, so private pages behind a last thread of your plan are free words too. `threads=2` behind a program says how many threads this program takes at most, for one such as `can` whose `fork` you ruled out with a fixed rate.

`programs/eight.txt` fills a whole chip, and in a test `await start_all(c, *join.plan(text))` starts a plan. `programs/eight_a.txt` and `programs/eight_b.txt` fill two chips which speak eight protocols with each other, and you can watch both and change each line at https://asic2027.netlify.app/lab.html#view=programs&pair=Eight+protocols+at+once. `join.py` sees no word behind a pointer such as `[z]`, so it prints `more` there and you have to keep such words apart. It does not judge rates either, which `tools/pace.py` below does for a whole plan.

## How fast a program may run

All threads take turns, so a program which keeps its rate alone may be late beside 13 others. `tools/pace.py` counts this without a run.

```
python3 tools/pace.py programs/jtag_tap.s         # how fast this program may talk
python3 tools/pace.py programs/jtag_tap.s 48      # what makes a burst on line 48 wait
python3 tools/pace.py programs/*.s                # a line for each program
python3 tools/pace.py programs/eight_a.txt        # a plan, with its own constants and beside its own 12 threads only
```

```
alone
  each delay is at least 1.00 times what it has to be
  an outside clock may run at 2.400 MHz
beside any 13 threads
  each delay is at least 1.00 times what it has to be
  an outside clock may run at 0.517 MHz
beside 13 threads which fork
  each delay is at least 1.00 times what it has to be
  an outside clock may run at 0.280 MHz
```

Then come lines of a path which decides, so you know which instructions to move or to save. [pace.csv](pace.csv) holds these numbers for all our programs, with an empty cell where a program has no such delay or clock. 42 of 173 have a delay which may be too short beside 13 others, so give such a program a slower rate or fewer neighbours.

`pace.py` follows each path from an event to a next `do`. With n instructions between, a burst is ready 5 + 3 n clocks after an event alone, and at most 18 + 16 n beside any 13 threads. Threads which never rest take fixed turns and leave us 17 + 14 n clocks, while threads which wake in step can all go first again and again. Beside threads which fork again and again a wait takes up to twice as long.

Our proof holds what this count rests on, for any program and all 14 slots. With all slots busy we also noted each start in 129 test files, and none of 4,658 bursts in 617 programs starts later than this count says, apart from one by a clock which a host took ([run 52924944076](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52924944076)). GitHub marks this run as failed, since two files reached our limit of 40 minutes and count only until then.

| Clocks | Proved as |
|---|---|
| a thread is ready 1 clock after its burst has ended | `burst_lets_go` |
| a ready thread waits for at most 13 others | `turn_within_n` |
| an instruction runs 2 clocks after its turn | `turn_is_run` |
| its thread is ready 3 clocks after this turn, unless this instruction has to wait | `ready_after_3` |
| a fork or a spawn ends within 17 clocks | `fork_ends_within_17` |

- An outside clock is taken to stay high as long as low
- A delay from memory is taken as long enough, and `pace.py` tells how many clocks it needs
- A loop, a queue or a rival may hold a burst up for any time, so `pace.py` counts such bursts and gives them no limit
- A claim may fail on any clock, so this count holds paths which no whole message takes, and calls `usb_fs_kbd` late even alone for one of these
- A host takes up to 3 clocks from all threads for each word, which this count leaves out

## Traps

- A delay counts from our last event, so begin a burst after a wait with `now`. Our first `hx711.s` had none and read eight zeros before a first bit, since our chip sent pulses without rest to catch up on 20 us
- A wire which only a resistor pulls up rises slowly, and a pad then sees short pulses beside its edges, so give such a wire a `clean` line and listen on its net, 4 clocks for I2C and 12 for 1-Wire. Both `swim` programs have no time for this at high speed, and `i2c_ctrl`, `i2c_multi` and `iec` drive and watch a wire in one burst, so these five listen to raw wires
- Data words hold random bits after power on, and `y`, `z`, `p`, `q` and `h` old values after a start, so set each one before its first use
- Read `io` once and before a next word arrives, since `io` holds one word and a second read blocks until a next one comes
- A branch compares a register with a number, so to compare two registers use `xor x, y` and test for 0
