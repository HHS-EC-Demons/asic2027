# Assembler

`tools/asm.py` turns text into words for our chip and needs nothing but Python. You write a program, run this program in a test beside a model of an outside part, then load equal words into a chip.

## A first program

An HX711 reads a weighing scale. A data wire falls once a reading is ready, each of 25 clock pulses then moves one bit, and a clock which stays high for 60 us turns this part off.

```
.equ HALF 60                    # 1 us, since a clock which stays high for 60 us turns this part off

        wire in=ui0 ck=uo0
        mov p, HALF
        do 1 { now: c0 }
ready:  sync                    # until our last pulse is over
        bset pins, 8, ready     # data falls once a reading is ready
        do 16 now { p: c1 ; p: c0 get } # time counts from here, not from our last pulse
        push 1, io
        do 8 { p: c1 ; p: c0 get }
        push 1, io
        do 1 { p: c1 ; p: c0 }  # pulse 25 asks for a gain of 128 next time
        jmp ready
```

A `do` line is a burst, so each event fires on an exact clock while this thread or 13 others compute. Here one round raises a clock wire, lowers this wire 60 clocks later and reads a bit, and `do 16` does so 16 times. `push 1, io` hands 16 bits to a host through queue 1.

Our first try had no `now` and read eight zeros before a first bit. A delay counts from our last event, and 20 us had passed since, so our chip sent pulses without rest to catch up.

## Test

`test/test_hx711.py` holds a model of this part, and `test/chip.py` holds everything a test needs.

```
cd test && make -B COCOTB_TEST_MODULES=test_hx711
```

| Call | Effect |
|---|---|
| `c = await fresh(dut)` | reset a chip |
| `await c.run("hx711")` | load and start `programs/hx711.s`, and `c.run("hx711", HALF=30)` changes a constant for one test |
| `c.set_ui(0, 1)` `c.set_uio(3, 0)` | drive a pad |
| `c.uo(0)` `c.uio_level(3)` | read a pad |
| `await c.push(0, [65])` `await c.drain(1, 2)` | write a queue, or read 2 words from one |
| `(await c.status())["late"]` | one bit for each slot with a late event |

A test finds a program by name, so a new pair of files needs no other change. With one more entry in `test/referee.py`, a sigrok decoder written by other people reads our pads too.

You can also change and run programs at https://asic2027.netlify.app/lab.html without any install.

## Lines

| Text | Meaning |
|---|---|
| `ready:` | a name for an address in program memory |
| `# text` | a comment |
| `.equ HALF 60` | a name for a number, given above any use |
| `.word RATES 65 130` | words of data memory from address `RATES` on, split by spaces |
| `clean net0, uio2, 4` | a thread more, which copies `uio2` to `net0` 4 clocks after each edge, so a pulse of up to 4 clocks stays out |
| `0x41` `HALF*2+1` `4\|1<<5` | a number, made with names, labels and `+ - * / % << >> & \| ^ ~` |
| `[RATES]` `[z+RATES]` | shared memory, where `z` adds an index |
| `[my+2]` `[my+z]` | a private page of 16 words |

Each instruction is in [isa.md](isa.md). A program holds up to 512 instructions, and data memory 512 words.

## Output

`python3 tools/asm.py programs/nine.s` prints a word of 32 bits for each instruction, starting at address 0, then a line such as `@001 0041` for each data word. Add a file name to write a file. [info.md](info.md) says how a host loads both.

An error names a line, such as `programs/hx711.s line 12, unknown action gte`.

## Traps

- After a wait, begin a burst with `now`, or first events are overdue and fire at once
- A wire which only a resistor pulls up rises slowly, and a pad then sees short pulses beside its edges, so give such a wire a `clean` line and listen on its net, 4 clocks for I2C and 12 for 1-Wire. 18 of our programs do so, and test files with a name in `_spikes` repeat their tests with such pulses. Both `swim` programs have no time to spare at high speed, and `i2c_ctrl`, `i2c_multi` and `iec` watch a wire in a burst that also drives this wire, so all of these listen to raw wires
- After power on data words hold random bits, and a start leaves old values in `y`, `z`, `p`, `q` and `h`, so set each one before its first use. Tests of our source start with random bits in all of these
- Read `io` before a next word arrives, since `io` holds one word
- A `fork` copies registers and settings but no private page
- If every guess fails, a last copy goes on at `h` with old values in each register, so a handler should load what it needs from memory
- A branch compares a register with a number, so to compare two registers use `xor x, y` and test for 0
- A copy blocks at `push` until no rival is left, so keep bytes at `[my+z]` until then
