# Signals of real devices

These are real signals from real devices, recorded by other people with logic analyzers and played in simulation into pads of our Verilog. No board took part.

## Which recordings

We wrote this rule before a first run.

1. Recordings come from [sigrok-dumps](https://github.com/sigrokproject/sigrok-dumps) at commit 0ad1347, whose README puts all files in public domain unless noted otherwise.
2. Protocol, wires and rate come from test lists of [sigrok-test](https://github.com/sigrokproject/sigrok-test) at commit fc52cda, so other people say what is true. A recording without an entry takes one from its own folder if both name their wires alike, and wire names of a recording are enough for i2c, jtag and swd, which need no rate.
3. Recordings without a sample rate or without samples are left out, and so are recordings made by software.
4. A sample rate is high enough with four samples a bit for uart, can and usb, and elsewhere if nine of ten clock pulses last two samples or more.
5. A sigrok decoder reads at least one whole word in a recording and complains at most once in ten words.
6. Play starts 2 ms before a first change and ends 2 s after it, or where a recording ends.
7. A seed puts wires on uio0 to uio3 in a random order, and free pads stay high.
8. Recordings of other protocols on one to four wires are played as well, and no name is right for these.

Our chip gets levels only, without a protocol, a wire order or a rate.

## What counts

| answer | meaning |
|---|---|
| right | protocol, all wires, rate and polarity are true |
| wrong | one of these is false, or a protocol outside our list got a name |
| undecided | no name came before a recording ended |

A name is followed by all traffic since recording began, and `diff` compares these words with words from a sigrok decoder, which reads same samples. Missing words were sent but not told, wrong words were told with another value, and extra words were told but never sent.

## Run

```
signals/build.sh
python3 signals/replay.py dumps sigrok-test --reader identify
```

`--program` takes another program file, and `signals/readers.py` holds one class for each way to answer.
