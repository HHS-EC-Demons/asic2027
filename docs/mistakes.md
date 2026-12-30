# Mistakes and what found each

Our tests had passed with every mistake in our first two tables, so a second column says why.

## In our chip

| What went wrong | Why our tests passed | What found this | What we changed |
|---|---|---|---|
| A `fork` could wait for good while other forks took each free slot | our model copied from our chip which thread runs on which clock, so both waited | reading our source again | [forks take turns](https://github.com/HHS-EC-Demons/asic2027/commit/76f78e3), and [`compare.py`](../test/compare.py) runs small programs at five paces, where pins have to agree |
| A first `mark` looked like an edge on a wire, because of an earlier repair | we had left out programs whose result depends on timing | these five paces | [a first mark is no edge](https://github.com/HHS-EC-Demons/asic2027/commit/d606e3f) |
| A thread from `spawn` kept an old output level while a new one was still pending | our model did so too | a proof for any program | [a new thread takes a pending level](https://github.com/HHS-EC-Demons/asic2027/commit/43dfd24) |

After we first froze our source at b997d14, 31 commits repaired rare faults in our chip. This command prints 32, since one more took us from 16 to 14 threads.

```
git log --oneline b997d14..6501428 -- 'src/*.v'
```

## In our programs

| What went wrong | Why our tests passed | What found this | What we changed |
|---|---|---|---|
| Our Sony remote sent frames without a pause | our own receiver needs none | a sigrok decoder | [frames start 45 ms apart](https://github.com/HHS-EC-Demons/asic2027/commit/82f5a42) |
| 11 of 24 Ethernet cases missed a frame | we compared names and wires, but no bytes | comparing each told byte | [our reader catches up between frames](https://github.com/HHS-EC-Demons/asic2027/commit/ed6fe6c) |
| A steady wave, low for five bits and high for one, got a name as CAN | we had played no such wave, which reads as a frame of zeros whose checksum is 0 too | a recording of an ADF4351 synthesizer | [a checksum of 0 no longer counts](https://github.com/HHS-EC-Demons/asic2027/commit/6fdceff) |
| An SPI clock at 5 MHz became our round number, so our program looked for a round which does not exist | our SPI messages were short | longer messages | [our program loads a round number from memory](https://github.com/HHS-EC-Demons/asic2027/commit/f22b015) |
| Our compiler got 3 of 1,000 protocols wrong | we had chosen test protocols ourselves | [a public lottery](invented.md) | [one](https://github.com/HHS-EC-Demons/asic2027/commit/5d0fdfa), [two](https://github.com/HHS-EC-Demons/asic2027/commit/9ac0317) and [three](https://github.com/HHS-EC-Demons/asic2027/commit/39538ed) repairs |
| A controller from our compiler stopped listening too soon, when a device has a slow clock and a long allowed pause | our modelled devices counted a pause by a perfect clock | [two of our chips](https://asic2027.netlify.app/lab.html#view=invent) talking on our page, in [language 53](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52623882919) | [a pause counts by a device's clock](https://github.com/HHS-EC-Demons/asic2027/commit/94d8719), in [our lottery's model](https://github.com/HHS-EC-Demons/asic2027/commit/ec5dbac) too |
| A device from our compiler drove its wire for good, once a damaged message on a bus with a select wire had cut its answer short | no test of ours had gone on after such a message | [two of our chips](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52615115342), where no later exchange worked in 4 of 467 protocols | [a device lets go of its wire](https://github.com/HHS-EC-Demons/asic2027/commit/869f6d8) before a next message |
| A device from our compiler answered up to 5 of our clocks late, where a bit of a UART is no whole number of clocks | no protocol we had drawn before left so little time | practice on 2,706 fast protocols, where 1 went wrong | [our compiler counts whole clocks](https://github.com/HHS-EC-Demons/asic2027/commit/114138fd) as our chip does |
| A device from our compiler gave no answer to a short frame right behind long ones, since our program was still busy with older bits | our judge sent a shortest frame first | practice on 2,953 more, where 1 went wrong | [our compiler also counts time for a short frame there](https://github.com/HHS-EC-Demons/asic2027/commit/2d4a46d2), [our judge sends one](https://github.com/HHS-EC-Demons/asic2027/commit/01a4ccd5), and each protocol we once got wrong [plays again](../invented/again.txt) before a new draw |
| Our I2C memory read a word before anybody had written this word | a simulator treats an unknown level as 0 in a branch | finished gates, where an unknown level spreads | [an empty page at a start](https://github.com/HHS-EC-Demons/asic2027/commit/59aa390), and [random bits](https://github.com/HHS-EC-Demons/asic2027/commit/c3dffef) in memory and registers before each test, which found this mistake in [`flash_guess` and `microwire_mem`](https://github.com/HHS-EC-Demons/asic2027/commit/4f760ca) and in [`sent_rx`](https://github.com/HHS-EC-Demons/asic2027/commit/caa9c14) too |
| 8 of 14 drawings on a real board got no answer | senders in our simulation began at once | [a Raspberry Pi](board.md#runs-on-hardware) which began later | [our program starts at a first edge](https://github.com/HHS-EC-Demons/asic2027/commit/24ffe2d) |
| 1 of 100 I2C transfers on a real board got no answer | edges in our simulation are steep | [a wire](board.md#runs-on-hardware) which only a resistor pulls up | [`clean`](https://github.com/HHS-EC-Demons/asic2027/commit/4f5b6ea) starts a thread which copies a wire only 4 clocks after an edge |
| Our PS/2 keyboard read each bit from a host right at a rise of clock, while a host may still change this bit | our own model of a host changes data only while clock is low | reading a PS/2 host which John Clayton wrote, before both met in simulation | [our keyboard reads at a next fall](https://github.com/HHS-EC-Demons/asic2027/commit/7ee5b6c9) |
| Our USB host began again with its first request, if a mouse refuses set protocol or set idle, our two last ones | our own model of a mouse takes each request | comparing our host with Linux, whose driver [goes on](https://github.com/torvalds/linux/blob/v6.12/drivers/hid/usbhid/hid-core.c#L1037) whatever a mouse answers to set idle | [our host goes on too](https://github.com/HHS-EC-Demons/asic2027/commit/94567244) |
| Our Sony receiver took some frames of an RC6 remote for words, and our RC6 receiver some Sony frames | each test had played one kind of remote | four kinds of remotes on one wire | [both check how soon a first bit comes](https://github.com/HHS-EC-Demons/asic2027/commit/0ced76b6) |
| 7 of 308 recordings got a right wire and a right rate for a UART, but upside down | our generator sent random bytes, while text without pauses fits both ways | [recordings by 81 strangers](signals.md) | open |

## In our checks

| What went wrong | What found this | What we changed |
|---|---|---|
| Our main proof also passed for a chip where a copy with rivals drives pins, because this proof took rivals from a signal of our chip | breaking our chip on purpose, in [run 52519905503](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52519905503) | [our proofs count rivals on their own](https://github.com/HHS-EC-Demons/asic2027/commit/f9f1d2d), and [`plant.py`](../formal/plant.py) plants this bug |
| Our proof with all 14 slots also passed for a chip where slot 13 never gets a turn, because our rules on turns began with a list which our chip itself keeps | planting bugs in slot 13 alone, in [run 52631918431](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52631918431) with 69 of 70 bugs caught | [our proof lists ready threads on its own](https://github.com/HHS-EC-Demons/asic2027/commit/92fd29a), and catches [all 73](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52656529861) |
| [Two](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52453952076) [runs](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52453955151) said success although no test had run, because a filter matched none | a log without a result | [a run without a test fails](https://github.com/HHS-EC-Demons/asic2027/commit/e32cebf) |
| Our script measured delays of two real pins while all four wires moved at once, so 382 of 8,640 answers of a real board seemed wrong | [a log of this board](board.md#result-on-a-real-board), since an edge beside another one comes sooner or later than a lone one | [our script moves one wire at a time](https://github.com/HHS-EC-Demons/asic2027/commit/70d1d46), and 8,616 answers are equal |
| A note of ours said 40,000 random runs where our logs held 4,672 | adding up our logs | [`claims.py`](../tools/claims.py) compares numbers in our docs with logs of our runs |
| Our reader of levels called right levels of 2 of 1,000 protocols wrong, because this reader took a data wire which never moves for high | playing [all 1,000](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52615115342) between two of our chips | [our reader starts at a first level of each wire](https://github.com/HHS-EC-Demons/asic2027/commit/d9b368c) |
| Our script for two chips stopped one chip before its select had ended, and after some damaged messages stopped reading before a device had given its words | practice on draws of our own | [one](https://github.com/HHS-EC-Demons/asic2027/commit/48f37f1) and [two](https://github.com/HHS-EC-Demons/asic2027/commit/04a6dc8) repairs |
| Our judge called a right program wrong, because our planted mistake, a wrong order of bits, changed nothing where all bits are 0 | practice on drawn protocols | [our judge plants only mistakes which change a bit](https://github.com/HHS-EC-Demons/asic2027/commit/3a8c30cc) |
