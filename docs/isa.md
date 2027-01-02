# Instruction set

Our chip runs at 60 MHz, so 60 clocks last 1 us, and up to 14 threads share one program memory of 512 words. Each thread owns a port, which touches wires on exact clocks while threads compute. An instruction takes 3 clocks, or as many clocks as threads compute if these are more than 3, and a blocked thread takes no time from others.

A thread may `fork` into up to 14 copies, where each copy holds a different guess about a signal and makes claims about levels on its wires. A false claim removes its copy on that same clock, along with every pending pin change. Nothing a copy does can reach a pin, a queue or shared memory until it is alone.

## Registers

| Name | Bits | Use |
|---|---|---|
| `x` `y` `z` | 16 | general, `z` also indexes memory |
| `p` `q` | 16 | delays in clocks, used by triggers `p` and `q` |
| `io` | 16 | word going to or coming from a port |
| `h` | 9 | handler, address to run after a failed claim, set by `mov h, name`, write only |
| `pins` | 15 | wire numbers for input, clock and output, set with `wire` |
| `mode` | 14 | line coding, set with `mode`, write only |
| `guard` | 7 | set with `guard`, write only |
| `t` | 16 | time of last event, read only |
| `now` | 16 | clock counter, read only |
| `id` | 4 | slot number, read only |
| `stat` | 5 | bit 4 alone, bit 3 late, bit 2 port busy, bits 1 to 0 state of `io`, read only |
| `pc` | 9 | read only |
| `zero` | 16 | always 0 |

Reading `pins` returns levels of ui in bits 15 to 8 and uio in bits 7 to 0.

Reading `io` blocks until a burst delivers a word. Writing `io` blocks while an older word still waits to go out, or while a running stream has delivered a word nobody read.

`t` is when a next event is due while a burst runs, and it is exact for 65534 clocks after an event.

`t`, `pins`, `id`, `stat`, `pc`, `now` and `zero` may only be a first source, as `now` is in `sub x, now, y`.

## Wires

| Name | Number | Meaning |
|---|---|---|
| `uio0` to `uio7` | 0 to 7 | both directions |
| `ui0` to `ui4` | 8 to 12 | input only |
| `uo0` to `uo5` | 8 to 13 | output only |
| `net0` to `net3` | 16 to 19 | on chip, any thread drives and any thread reads |
| `tape0` to `tape3` | 20 to 23 | four recorded wires, input only |

`wire in=ui0 ck=uio1 out=uo0` sets all three, and any left out becomes none, which is 31. A program with wires in a table writes `pins` itself, as input plus 32 times clock plus 1024 times output. A level arrives 2 clocks after its pad changes, or 3 on `tape0` to `tape3`, and a pad changes 1 clock after its event fires, so an answer takes 3 clocks from pad to pad, or 1 clock from thread to thread over a `net`. A wire keeps its last level, even once its thread has ended, until any thread drives or releases this wire. An unset input and a released `net` wire read high, and a released `uo` pin goes high. `ui1` and `uo1` share a number, so `c0` with `ck=ui1` drives `uo1`.

## Bursts

`do 8 { p: put c0 ; p: c1 get }` repeats its one or two events 8 times, 16 at most, and a next instruction runs once this burst has ended. An event has a trigger, then at most `get`, one action on `out`, one on `ck` and one claim.

| Trigger | Fires |
|---|---|
| `now` | at once |
| `p` `q` | that many clocks after last event |
| `rise` `fall` `edge` | on a change of `ck` |
| `high` | once `ck` has stayed high for `p` clocks, counted from last event if it is high as this wait begins |

| Action | Effect |
|---|---|
| `get` | read `in` as next bit of a word for `io` |
| `put` `putn` | drive `out` with next bit of `io`, or its inverse, so 4 rounds send bits 3 to 0, or 0 to 3 with `lsb` |
| `d0` `d1` `dz` | drive `out` low, high, or release it |
| `dcopy` `dflip` | drive `out` with level of `in`, or flip it |
| `c0` `c1` `cz` | drive `ck` low, high, or release it |
| `is0` `is1` | claim `in` is low or high |
| `isout` | claim `in` equals what this thread drives on `out` |
| `ismatch` | claim `in` equals next bit of `io` |
| `issame` | claim `in` equals its last `get`, and on an edge trigger, claim no change on any clock before that edge |
| `isflip` | claim `in` differs from its last `get` |
| `ispair` | claim `in` and `ck` differ |

`do 8 now { ... }` fires its first event at once whatever its trigger says. Edge triggers sample `in` one clock before their edge. No burst sees what `ck` did between two bursts, so a `now` just before a `high` starts a fresh count.

A new `wire` or `mode` acts at once on a burst which still runs, so another level on `ck` counts as an edge, while a new `p` or `q` counts from a next event on.

Delays count from when an event was due, so instruction time between bursts causes no drift. A next burst is ready 5 clocks after a last event, or up to 18 beside any 13 threads, and each instruction between adds its time, so a shorter delay is overdue. An overdue event fires at once and sets `late`, even if its claim fails, but an overdue `high` leaves it clear. A delay of 0 is always overdue, so its event fires one clock after last event. A thread counts 65534 clocks since its last event and no more, so after a longer gap a timed event fires at once and a next delay counts from one clock before. A thread started by a host counts from its start.

Each round moves one bit, so a second `put` repeats it. After a `get`, a `put` or `ismatch` in that same round uses a bit just received, which relays a wire one event later. With no word waiting, `put` sends zeros. Two actions on one wire on one clock have no defined result, even from two threads.

A `do` takes a waiting `io` word, even with no `put`. `do 8 stream { ... }` instead repeats without end while its thread goes on, delivers a word every 8 rounds and takes a new word from `io` whenever one waits. `late` is also set when a stream delivers a word before its last one was read, or while a write of `io` is under way. Once a stream has ended, a write of `io` replaces an unread word and leaves `late` clear. With no word waiting, a sending stream ends after its last word. A receiving stream ends at a failed claim or `idle`. After a failed claim, words already delivered can still be read, and its next `do`, `sync`, `fork`, `spawn`, write of `io` or empty `io` read goes to `h`, also one that already blocks.

After a `get`, `io` holds received bits in low places, and above these higher bits of a word which this burst took, or zeros.

## Line coding

`mode lsb nrzi` turns on named options, and `mode` alone clears all.

| Option | Effect |
|---|---|
| `lsb` | low bit first, otherwise high bit first |
| `inv_in` `inv_ck` `inv_out` | invert that wire |
| `nrzi` | 0 flips a line, 1 keeps it |
| `diff` | `ck` drives inverse of `out` |
| `od` | open drain, a wire is only pulled low |
| `sync` | an edge on `ck` before a timed event skips to last event of its round, which fires `q` clocks after that edge if it is a timed one |
| `limit` | an edge trigger fails `q` clocks after last event, unless its edge comes on that clock |
| `stuff=6` | after 6 ones, insert or remove a 0 |
| `same` | with `stuff=5`, count equal bits and insert their inverse |
| `tape` | use tape time |

`guard uio0 high` fails a running burst whenever that wire reaches that level. `guard off` removes it.

A burst with no `get` or `put` skips `stuff`. A count of bits outlasts a failed claim or `idle`, and a new `mode` clears it. After `idle`, delays count from last event plus any delay already running, so with `limit` from its deadline, and a sum above 65536 clocks counts as overdue.

`nrzi` and `dflip` start from low in a thread a host starts, whatever level a wire has or a `pin` gave, and a next burst goes on from a last level. `limit` turned on beside an edge trigger that already runs fails that trigger at once. `ispair` on an edge trigger fails for two wires which change together, since `in` is sampled a clock before. `stuff=1 same` inserts bits without end.

## Compute

| Instruction | Effect |
|---|---|
| `mov a, b` | copy a register or number |
| `add` `sub` `and` `or` `xor` `shl` `shr` | `add x, y, 3` or `add x, 3`, and a shift uses low 4 bits of its count |
| `rev x, y, 8` | reverse low 8 bits |
| `par x, y, z` | parity of `y` and `z` ANDed |
| `crc io, 8, slot1, wide` | step a CRC held in `x`, by 1 or 8 bits, low bit first. `slot1` picks polynomial 1, `wide` keeps high half in `y` |
| `ld x, [z+4]` `st x, [z+4]` | shared memory, 512 words |
| `ld x, [my+z]` `st x, [my+3]` | private page of 16 words |

Shared words 0 to 127 are free, 128 to 255 hold queues, 256 to 479 hold private pages in slot order, and those above are free. A sum wraps around at 512, or at 16 in a private page.

## Flow

| Instruction | Effect |
|---|---|
| `jmp a` `jal x, a` `jr x` | jump, call, return |
| `jr x, a` | jump to `a` plus `x`, so each copy goes its own way |
| `beq x, 5, a` `bne` `blt` `bge` | jump if `x`, unsigned, is equal, not equal, below or not below a number under 8192 |
| `bset x, 3, a` `bclr x, 3, a` | jump if bit 3 is 1, or 0 |
| `dec x, a` | subtract 1, jump unless `x` was 1 |
| `push 1, x` `pull x, 1` | one of 8 queues of 16 words, blocks on full or empty, with no equal shares promised to threads on one queue |
| `pin uo1, high` | drive a wire `low`, `high`, or `off` |
| `irq` | raise irq pin for a host |
| `sync` | wait until a stream ends, since any other `do` has ended already |
| `idle` | stop a burst and empty `io` |
| `halt` | end this thread, its burst and pin changes still pending |

## Guesses

| Instruction | Effect |
|---|---|
| `fork 8` | become 8 copies, 14 at most, `x` holds 0 to 7, `late` is clear in new ones, blocks until 7 slots are free and a burst ends |
| `spawn a` | start an unrelated thread at `a` with `x` 1 and a copy of all else but `late` and pending pin changes, blocks until a slot is free and a burst ends |
| `claim x == 5` | also `!=` `<` `>=` `set` `clear` |
| `fail` | a claim nothing can meet |
| `cut` | remove all rivals, unless a claim of its own burst fails on that clock |
| `solo` | block until alone |

A thread issues again 10 clocks after its `fork` or `spawn`, and new threads issue 3 clocks after that. When other threads need every clock either may take up to 26. A private page belongs to a slot, so a new thread finds old words in its own.

A start by a host goes before any `fork` or `spawn`. Of those which could go but for copies of another, one goes after at most 13 others, in slot order.

If a copy fails while rivals remain, it ends. If every remaining copy fails on one clock, one in lowest slot goes on at `h` with none of its pending pin changes. A lone thread that fails also goes on at `h`. Registers keep whatever this copy put there, so a handler should load what it needs from memory. A `claim` that fails beside a stream does so while that stream runs on.

Copies that are not alone keep pin changes pending, and block on `push`, `pull`, `pin`, `irq`, `spawn`, `mark`, `rewind` and shared `st`. A survivor applies pending levels on its first clock alone, to wires its `wire` names by then.

## Tape

`mark ui0` starts recording `ui0` to `ui3` and remembers this moment. It also takes `uio0`, `uio4` or `net0`. A change on any of four wires takes one of 512 words, and silence takes none. Silence above 2047 clocks is kept to 64 clocks, so play may be that much shorter. Before any `mark`, `tape0` to `tape3` follow `uio0` to `uio3` and tape time is real time. A later `mark` of those same wires only remembers a new moment, and a `mark` which starts a recording remembers its next clock and causes no edge. Play reaches other wires only after all it still has of older ones. If it has two such marks ahead, only a last one causes no edge.

`rewind 8` returns to a marked moment and plays from there at 8 clocks per clock until play reaches real time. It takes powers of 2 up to 128. It fails without a marked moment or after 511 changes have overwritten one, and play then stays where it was. Time since a thread's last event goes on over a jump, so a program fires `now` first to count from there. A `rewind` moves tape time of every thread.

Threads in `mode tape` count tape time and should listen on `tape0` to `tape3`. Tape time stops whenever such a thread runs no burst, holds an unread word of a stream, or blocks on a full queue, then plays at its last `rewind` speed, 8 at reset, until play reaches real time. Tape time goes on while a thread blocks at `solo`, at `pull`, or at a `fork` for lack of free slots, and stops counting 131071 clocks after a last change. So a program in `mode tape` sees each input edge however long it computes, and a guess made late sees exactly what an early guess saw. For more guesses than slots, a handler may `rewind` and `fork` a next round, as `identify.s` does for 124 guesses. A mark set by such a thread is a moment in tape time. An overdue event leaves `late` clear in `mode tape`, a thread counts 65280 clocks since its last event, and `now` stays real time.

Pin changes stay pending and `pin` blocks until play reaches real time, but queues work at once. Play more than 511 changes behind loses input and sets a flag in host status. Each change and each step of play needs a clock of one memory, so play rests while recorded wires change on every clock.

In fast play a step is as many clocks as play runs per clock. A timed event may fire up to one step late but gets levels of its own time, `now` may come up to one step late, and events and edges, also of two bursts in a row, need at least one step between them, so keep speed below a quarter of a bit. After `rewind 1` play falls about 2 clocks further behind with each change.

## Encoding

| Bits 31 to 30 | Kind |
|---|---|
| 00 | burst |
| 01 | compute |
| 10 | branch or claim |
| 11 | system |

| Burst bits | Field |
|---|---|
| 29 | first event fires now |
| 28 | stream |
| 27 to 24 | count minus 1 |
| 23 to 12 | first event |
| 11 to 0 | second event, 0 for none |

| Event bits | Field | Values from 0 |
|---|---|---|
| 11 to 9 | trigger | none, now, p, q, rise, fall, edge, high |
| 8 | get | |
| 7 to 5 | data | none, put, putn, d0, d1, dz, dcopy, dflip |
| 4 to 3 | clock | none, c0, c1, cz |
| 2 to 0 | claim | none, is0, is1, isout, ismatch, issame, isflip, ispair |

Our assembler gives each first event a trigger, and one without a trigger fires at once.

| Compute bits | Field |
|---|---|
| 29 to 26 | mov, add, sub, and, or, xor, shl, shr, rev, par, crc, ld, st |
| 25 | second source is a number |
| 24 to 21 | target |
| 20 to 17 | first source |
| 16 | address adds `z` |
| 15 to 0 | number, or second source in bits 2 to 0 |

| Branch bits | Field |
|---|---|
| 29 | claim |
| 28 to 26 | equal, not equal, below, not below, bit set, bit clear, dec, always |
| 25 to 21, 16 to 9 | number |
| 20 to 17 | source |
| 8 to 0 | target |

| System bits | Field |
|---|---|
| 29 to 26 | halt, fork, cut, solo, push, pull, pin, spawn, jr, jal, irq, idle, sync, tape |
| 24 to 21 | target |
| 20 to 17 | source |
| 8 to 0 | address, count, queue, or pin code and wire |

Register numbers 0 to 15 are x, y, z, p, q, io, t, h, pins, mode, guard, id, stat, pc, now, zero. Bits 0 to 8 of `mode` are inv_in, inv_ck, inv_out, lsb, nrzi, diff, od, sync and limit, bits 11 to 9 hold a count for stuff, bit 12 is same and bit 13 tape. `guard` holds a wire in bits 4 to 0, its level in bit 5 and 1 in bit 6.

## Host port

Host is an SPI controller in mode 0, high bit first, at most a fourth of clk, or a fifth where pads take 20 ns. `uo7` changes 2 to 3 clocks after sck rises, so each bit has most of a period to get through pads before a next rise. At 60 MHz our source gave random words back right up to 20 MHz, up to 16 MHz with 10 ns lost in pads and up to 14 MHz with 20 ns, in [run 53155745377](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53155745377). `ui7` is sck, `ui6` is data in, `ui5` is select, `uo7` is data out and `uo6` is irq. A frame is a command byte, an address for some commands, then any number of 16 bit words.

| Byte | Command | Address | Words |
|---|---|---|---|
| 0x10 | write program | half word | low half first |
| 0x20 | write data | word | any |
| 0x30 | read data | word | any |
| 0x4q | push to queue q | | any |
| 0x5q | pull from queue q | | any |
| 0x60 | start a thread | | address |
| 0x70 | stop threads | | one bit each |
| 0x80 | read status | | alive, alone, late, queues, irq, 0x2027, tape |
| 0x9t | read registers of thread t | register | any |
| 0xA0 | write polynomials | half word | slot 0 low, slot 0 high, slot 1 low, slot 1 high |

A start takes a free slot. Its thread begins with `x` 0, no wires, `mode` 0, no guard and an empty `io`, while `y`, `z`, `p`, `q` and `h` keep what a last thread left in that slot. With none free a start stays pending until one is, and any command but a status read or a next word of its frame drops a pending start. Slots 14 and 15 do not exist, and reading registers of one returns those of slot 0. A host reads `h`, `mode` and `guard` as 0.

Queue status holds a bit for each queue with room in bits 15 to 8, and for each queue with a word in bits 7 to 0. A push by a host to a full queue drops its word, and a frame that ends inside a pulled word loses this word. Reading word irq clears irq.

Tape status holds bit 11 input lost, bit 10 play is live, bit 9 mark still valid, and next word number in bits 8 to 0.

Data addresses 0x200 to 0x3FF reach tape. A tape word holds new levels in bits 15 to 12, and bits 10 to 0 count clocks since last change, times 64 when bit 11 is set.

Each word read takes 24 clocks of sck. First 8 return zeros and a flag bit last, and 16 data bits follow. Flag and data are 0 when a queue was empty. Threads go first at data memory, but a host gets each of its words within 3 clocks, so an instruction which wants memory may wait a clock for a host, and [at most once in 36 clocks](../formal/apart.sby). Tape has no such rule, so flag is 0 and data means nothing when its wires changed on every clock since a word of it began, and a write there may get lost.
