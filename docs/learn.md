# A language nobody told us

Two strangers talk on up to four wires in a language from [our public lottery](invented.md). Our chip only listens, a program on a host writes this language down in about ten lines, and from these lines our chip then takes either side. In a public draw of 1,000 such languages our chip learned 945 in simulation, and in a later draw [946 of 1,000 on three real FPGA boards](board.md#result-of-this-draw).

## Result

[Our only run](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52865032039) of this draw ended on December 31, 2026, 04:24 UTC. Our chip learned 945 of 1,000 protocols, our compiler stops for 45, 10 were missed and none was broken, and [learn35291212.csv](learn35291212.csv) has a line for each. No part ran twice, and 945, 45 and 0 lie within [what we expected](#what-we-expect).

| Code | Protocols | Learned | One side | Gave up | Wrong | Broken | Stopped |
|---|---|---|---|---|---|---|---|
| clocked | 306 | 286 | 2 | 1 | 0 | 0 | 17 |
| async characters | 159 | 154 | 0 | 1 | 1 | 0 | 3 |
| pulse width or distance | 159 | 152 | 0 | 0 | 1 | 0 | 6 |
| Manchester | 133 | 127 | 0 | 0 | 0 | 0 | 6 |
| plain levels | 100 | 97 | 0 | 0 | 1 | 0 | 2 |
| flips | 74 | 69 | 2 | 0 | 1 | 0 | 2 |
| biphase | 69 | 60 | 0 | 0 | 0 | 0 | 9 |
| all | 1,000 | 945 | 4 | 2 | 4 | 0 | 45 |

| Wires | Protocols | Learned | One side | Gave up | Wrong | Broken | Stopped |
|---|---|---|---|---|---|---|---|
| 1 wire | 414 | 394 | 1 | 1 | 3 | 0 | 15 |
| 2 wires | 303 | 287 | 2 | 0 | 1 | 0 | 13 |
| 3 wires | 186 | 174 | 1 | 0 | 0 | 0 | 11 |
| 4 wires | 97 | 90 | 0 | 1 | 0 | 0 | 6 |

| An answer holds | Protocols | Learned | One side | Gave up | Wrong | Broken | Stopped |
|---|---|---|---|---|---|---|---|
| no answer | 250 | 241 | 0 | 0 | 1 | 0 | 8 |
| no words | 265 | 251 | 1 | 1 | 1 | 0 | 11 |
| words of a request | 123 | 113 | 1 | 1 | 0 | 0 | 8 |
| words from memory | 362 | 340 | 2 | 0 | 2 | 0 | 18 |

All 45 stops are limits of our compiler on fast lines, as in [our lottery](invented.md), and one side still passes in 28 of these. A controller works in 968 protocols and a device in 954.

| Control | Runs | Noticed |
|---|---|---|
| another protocol | 1,922 | 1,922 |
| a changed detail | 1,895 | 1,895 |
| swapped wires | 1,105 | 1,105 |

Our Verilog ran 110,309,071,041 clocks for this, and our learner took 0.4 seconds in a middle case and 49.4 at most.

| Missed | Verdict | Cause |
|---|---|---|
| 23, 742 | wrong | a crc which takes each field from its other end stayed hidden, one with too many moving bits for 40 exchanges and one with a rare polynomial |
| 317 | wrong | a count began with three zeros, our learner took these as part of a lead, and stuffing counts across this border |
| 156 | wrong | all times of its pulses were even, so our learner read a unit twice as long, and our chip let go of a shared wire too late |
| 217, 913 | one side | each field has a parity bit, and our learner cut a constant and a check of a request at wrong places |
| 263 | one side | our learner wrote one field more than needed, and our compiler is too slow for this one on a fast line |
| 544 | one side | last bits of a constant answer looked like rest, so a wrong bit there went unnoticed |
| 615 | gave up | an exchange is longer than our tape |
| 765 | gave up | all frames were alike, so nothing told how long a character is |

On paper 23 passes with one line of our learner repaired and 317 with a corrected description, and neither repair is in our code. 156 passes on paper as learned, so only our Verilog noticed this one. All other causes come from reading both descriptions side by side.

## One protocol from start to end

Number 65 of seed `mine` has four wires, a crc and an answer from memory. This one is no part of our draw, so anyone can play this talk on paper in a few seconds with `python3 learn/run.py paper mine 66 --only 65`. Both strangers and our judge know these lines, and our learner never gets them.

```
wires   back select clock data
code    clock second
rate    1770 3%
rest    high
order   high
select  low 3 2
send    reg:6 check
reply   after 4 word:8*2=memory[reg+1] check
check   crc 16 poly 0x8005
gap     8
```

From 40 exchanges come 6,110 words, and each holds levels of four wires with clocks since a change before.

| Word | back | select | clock | data | Clocks |
|---|---|---|---|---|---|
| `58c1` | 1 | 0 | 1 | 0 | 12,352 |
| `1926` | 1 | 0 | 0 | 0 | 18,816 |
| `95f7` | 1 | 0 | 0 | 1 | 1,527 |
| `d8e7` | 1 | 0 | 1 | 1 | 14,784 |

In 0.3 seconds our learner turned these words into a language.

```
wires   back select clock data
code    clock second
rest    high
rate    1718 1%
select  low 3 2
gap     8
order   high
send    place:6 check
reply   after 4 got:8*2=memory[place] check
check   crc 16 poly 0x8005
```

Names differ, since a wire tells how a field behaves and not what a field means, and no wire tells from which place a device reads. Our compiler wrote programs of 83 and 73 words from these lines, and on paper both sides passed.

## What this does not show

Both strangers, our chip and all wires are simulated here, so no noise and no gates had a part in this. [Three real boards](board.md#result-of-this-draw) learned other languages from a later draw, where strangers and our chip sit in one FPGA, so no cable had a part there either. Strangers of this draw come from our own generator, and we tuned our learner on practice protocols of this same generator, so a share of 1,000 counts for this family of languages and for no other. A learner which has to hear acknowledge bits within a frame, several kinds of request, block codes, whitening or several data wires side by side finds nothing, since [our language](describe.md) has no words for these.

This talk is friendly to a learner. Values are random, so every field moves. In real traffic a field may hold one value for a whole day, and our learner would write this field as a constant. A part nobody ever heard stays unknown as well, such as stuffing in a talk without a long run of equal bits, and a guess about it may fail in an exam. An answer which never moves its wire looks like no answer at all, and a wrong bit in a constant field goes unnoticed if this bit looked like rest in all we heard.

Our tape ends a recording after 512 changes of a fast line, and a frame with far more never comes as a whole. Our learner names fields `place`, `got`, `fix` and `any`, since a wire tells how a field behaves and not what a field means.

## A copy in our Lab, and a repair

`web/learn` holds a copy of our learner in JavaScript. Frozen learner and copy gave equal answers for 15,301 recordings, 11,600 from a model, 265 from our Verilog and 3,436 with faults put in. These come from all finished parts of runs [1](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52881852050), [2](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52868044241) and [3](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52865120376), where 2 and 3 were cancelled before their end. Four more recordings with faults took over 10 minutes and were not compared.

One of 11,865 recordings without faults ended our frozen learner with an error. Where an answer with parity seems to start right behind its request, `still()` in `learn/learn.py` set `early` to -2. An exam would count this as broken, which happened to none of our 1,000. We repaired this after our draw, in one line of our learner and one line of its copy, and 945 counts for our learner before this repair. [Compared again](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52901124945) on 4,400 recordings both still give equal answers, none of 3,600 without faults ends with an error, and 6 of 800 with faults put in do.

Our draw on real boards then found one more such error. For language 893 our learner tried a guess where messages have two lengths and no field tells which, and ended in place of a next guess. It drops such a guess [now](https://github.com/HHS-EC-Demons/asic2027/commit/0cdf2df9), so does its copy, and both give equal answers for our board's recordings of all 12 languages missed there. [`again.txt`](../learn/again.txt) plays this language again, and 945 and 946 both count for our learner before this repair.

```
echo 2786 | python3 -B web/test/learn.py frozen paper
```

## What is heard

Every protocol gets this same amount of talk, whatever its language is.

| Part | Rule |
|---|---|
| Strangers | a controller and a device, models in Python which read a description by themselves and share only a parser with our compiler |
| Talk | 40 exchanges, for 0.2 s at least and 20 s at most |
| Values | any value a description allows, and random words in memory of a device |
| Answers | at a random time of an allowed window |
| Pauses | 1 to 2 times a shortest one, and in half of all cases up to 4 ms more |
| Clocks | one side is fast and one is slow, each by a full stated error |
| Edges | each strays by up to a tenth of a bit, of half a bit in clocked, Manchester and biphase codes, or of a unit in pulses |
| Start | our chip begins to listen at a random moment of a first exchange |
| Recording | `learn/ear.s` notes each change of `uio0` to `uio3` with its time on our tape, and a host reads this tape through SPI while it fills |
| Holes | our tape holds 512 changes, so on a fast line a host loses some and goes on in a next pause |

Our learner is a process of its own, which gets words of this tape and nothing else, so no seed, number, rate, role or name of a wire. All a learner has besides is [our language](describe.md) with a range for each part.

## How a language gets learned

| Step | Evidence |
|---|---|
| Wires | a clock has even steps, and a select wire frames all others with pauses of many lengths |
| Unit and code | times between changes are whole units of a pulse, half a bit, a bit or a character |
| Lead and stuffing | all frames begin alike, and no run of bits gets longer than some number |
| Turns | pauses, lengths, two clocks and how late a wire moves tell a request from its answer |
| Count | a number in each request which goes with lengths of frames |
| Check | two frames of one length differ by a multiple of a crc polynomial, and a sum needs right borders of fields |
| Answer | each part is constant, follows from part of a request, or comes from memory and repeats whenever some request bits repeat |
| Choice | of all readings one which leaves fewest bits unexplained wins |

At last our compiler writes both programs. Where a program would come late, our learner writes less clock error, a later answer, a shorter pause or fewer words, as long as all we heard still fits.

First and last bits of a frame may look like rest. Our learner writes such bits as a longer pause, or takes a part of a pause for such bits where a wire has to be driven, and either reading makes equal wires.

### Only simple programs

Our compiler also writes [tight programs](invented.md#programs-for-tight-times) for lines which are too fast for a simple one, and such a program has next to no time to spare. Learned lines are never exact, and a real pin of our boards gave an edge [up to one clock early or late](board.md#result-on-a-real-board). So we let our chip learn 287 languages which need tight programs, all at 400,000 bits a second or more, and speak each with such programs, [once with each edge on its clock and once with each edge moved by up to one clock](https://github.com/HHS-EC-Demons/asic2027/actions/runs/53329466130).

| Edges | Languages | Learned | One side | Gave up | Wrong |
|---|---|---|---|---|---|
| on their clock | 287 | 276 | 7 | 3 | 1 |
| up to one clock early or late | 287 | 235 | 15 | 25 | 12 |

With moved edges our learner also reads more languages wrongly, and 12 sides which ran a tight program went wrong against none with exact edges. A wrong program is worse than none, so our chip speaks a learned language only with simple programs, here and on our page. Where one is too slow our compiler names a limit, as in our draws. `--tight` still plays tight ones, and `--pins` moves edges.

## What gets judged

Our compiler turns these learned lines into two programs, and our Verilog takes an exam with each. Our chip first answers a model controller of a true protocol and then sends requests to a model device, both from [our lottery](invented.md), with new random values and with clocks as before.

| Exchange | What has to happen |
|---|---|
| fewest words, most words, fewest again, then a random one | every level, time and value is right for a true protocol, a shared wire is free in time, and a host gets every value |
| one wrong bit, where a check or a parity bit covers it | a device stays silent, or a controller tells its host |
| a wrong constant | a device stays silent |
| no answer | a controller tells its host |

A good exchange follows each of these last three.

| Verdict | Meaning |
|---|---|
| learned | our chip passes on both sides |
| one side | our chip passes on one side |
| wrong | our chip passes on none |
| gave up | our learner writes no description and says why, even if our compiler would stop as well |
| broken | our learner, our exam or a simulation stopped with an error or took too long, which is a fault of our own |
| stopped | our compiler names a limit for a true description too, whatever our learner wrote |

Only a first row counts as learned, and a broken protocol is never played again by itself. Many descriptions fit one wire, so nobody compares them, and these rules keep an exam fair.

| Question | Rule |
|---|---|
| Which values | any a true description allows, also ones nobody heard, such as a highest count |
| Whose words | words between host and chip follow a learned description, and our judge turns a true frame into bits and reads these as a learned one |
| Free fields | our controller sends new random bits wherever a learned description leaves a choice |
| Memory | what a device keeps is no part of a language, so our chip gets equal words at places a learned description reads |
| No place | a frame which only one of both descriptions can hold is wrong without a run |
| Long counts | our learner expects a highest count from all counts heard, as far as our compiler can go |

## Controls

Each side which passed runs again with each of these, and an exam has to notice.

| Control | What our chip runs |
|---|---|
| another protocol | a description learned from a next protocol of this draw |
| a changed detail | its own with one constant, check, parity, lead, rate, bit order or meaning of a level changed |
| swapped wires | its own with two wires swapped, if there are two |

A control which nobody notices stays in our table, and no verdict changes by it.

## Who did this first

[Chameleon](https://github.com/vignesh-nagarajan-vn/Chameleon-ASIC/blob/main/docs/learning/README.md) learned 875 of 1,000 drawn protocols in simulation and 859 of another 1,000 on five FPGA boards, on one wire, in one direction and with no answers. Separate processes, an exam which looks at wires only and controls which have to fail come from there, and no code or text does. Its boards talk over real wires, while on [our boards](board.md#result-of-this-draw) all four wires end inside one FPGA.

## Run it

```
sh learn/build.sh                                 # needs docker and g++
python3 learn/run.py play mine 5 --out part.json  # 5 protocols from a seed of yours
python3 learn/run.py table part.json
python3 learn/run.py paper mine 5 --out part.json # a model listens, no Verilog
```

## Rules

| Part | Frozen at |
|---|---|
| Chip | `src` at commit 34c0d131 |
| Assembler and compiler | `tools` at commit 50f3ccd8 |
| Generator | `invented/draw.py` at commit 3a8c30cc |
| Models and judge of an exam | `invented` at commit aaf699fe |
| Talk, recorder, learner and exam | `learn` at commit d9b655d7 |
| Lottery | [drand](https://drand.love) quicknet, round 35291212, due on 2026-12-31 at 00:30:00 UTC and named [41 minutes before](draws.md) |

A run on GitHub is pushed before this round is out, and its parts sleep until then. `invented/draw.py` turns this number into 1,000 descriptions, and nobody reads or edits a recording, a learned description or a program. We run this draw once and publish its first result, whatever comes out, with a line for each protocol. Only a part on a lost machine of GitHub runs again, with this same number, and a first complete result of a part counts. A learner gets 300 seconds for a protocol, a simulation 2.5 hours and a part 4.5 hours, and a protocol without a result by then is broken. Repairs after this result count only in another draw from a later round, told as such.

## What we expect

We wrote this before our draw, so a reader can compare a result with what practice gave.

| Seeds new to our learner | Protocols | Lowest | Middle | Highest |
|---|---|---|---|---|
| on paper, runs 6 to 12 | 15 times 1,000 | 91.5% | 93.8% | 94.7% |
| on our Verilog | 442 of p6, 472 of p14, 300 of p26 | 86.2% | 92.4% | 95.7% |

We expect 915 to 950 protocols of 1,000 learned, 30 to 57 stopped by our own compiler, and none broken. Our compiler stops more often on fast lines, which is why p6 is lowest, and p6 and p14 ran with older code.

## Practice

Before these rules we practiced on seeds of our own, repaired our learner after each run and went on to a new seed. On paper a model in Python takes both sides of an exam while our compiler still writes both programs, so a run of 1,000 takes minutes.

| Run on paper | New seeds | Learned of 1,000 when a seed was new |
|---|---|---|
| [1](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52670093065) | p1 | 783 |
| [2](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52672727515) | p2 | 834 |
| [3](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52676591017) | p3 | 909 |
| [4](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52694373647) and [5](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52708060783) | p4, p5 | 925, 929 |
| [6](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52714970849) | p7, p8, p9 | 939, 939, 915 |
| [7](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52732296769) | p11, p12, p13 | 937, 942, 941 |
| [8](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52744025818) | p15, p16 | 947, 932 |
| [9](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52793632813) | p20, p21 | 938, 935 |
| [10](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52800613754) | p22, p23 | 921, 941 |
| [11](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52806808416) | p24 | 930 |
| [12](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52842706240) | p27, p28 | 934, 946 |

Our compiler stops for 30 to 57 of each 1,000 true descriptions, and no learner can win these. With code of our draw, [run 13](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52860846328) learned 8,486 of 9,000 from seeds we had repaired on, missed 88 and was stopped by our compiler for 426.

| Run on our Verilog | Protocols | Learned | One side | Gave up | Wrong | Broken | Stopped |
|---|---|---|---|---|---|---|---|
| [p6](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52716725463), only rates of 100,000 or more | 442 | 381 | 13 | 4 | 5 | 0 | 39 |
| [p14](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52752461818), ended by hand after half of its parts | 472 | 436 | 8 | 3 | 3 | 0 | 22 |
| [p26](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52816956340) | 300 | 287 | 2 | 0 | 1 | 0 | 10 |
| [a slow part of p14](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52843753191) once more | 33 | 31 | 0 | 0 | 0 | 0 | 2 |
| [ten of p26](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52860890893) once more, with code of our draw | 10 | 9 | 1 | 0 | 0 | 0 | 0 |

| Control noticed | p6 | p26 |
|---|---|---|
| another protocol | 795 of 795 | 582 of 582 |
| a changed detail | 781 of 781 | 573 of 578 |
| swapped wires | 424 of 424 | 347 of 347 |

All 5 unnoticed ones, for protocols 15, 62, 89, 132 and 213 of p26, changed one bit of `fix0`, where our controller holds a data wire between a request and its answer and nobody reads. Since then a changed detail is never one of these bits, and both runs of old protocols noticed all controls.
