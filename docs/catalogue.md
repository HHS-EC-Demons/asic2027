# Sigrok's catalogue

[Sigrok](https://sigrok.org) is a free logic analyzer, and people read unknown wires with its decoders. Its library holds 131 of these at commit [71f4514](https://github.com/sigrokproject/libsigrokdecode/tree/71f451443029322d57376214c330b518efd84f88). Eight only measure or filter wires, and our chip plays all other 123, without any change in `src`.

| Count | |
|---|---|
| decoders which read pins of our chip | 123 of 123 |
| cases which agree | 136 of 136, [run 52618907139](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52618907139) |
| words we compare | 4,859 |
| programs written for this list | 9 |
| left out, since these are no protocols | `counter`, `guess_bitrate`, `i2cdemux`, `i2cfilter`, `jitter`, `numbers_and_state`, `signature`, `timing` |

In each case our source runs in Icarus Verilog with its programs loaded, a sampler takes levels of our pins, and sigrok's own command line reads these samples. We wrote down before what a decoder has to say, from a data sheet of a part or from a protocol's text. A case agrees if each word comes in this order, none is missing, none is added, and our own test of this traffic passes too.

A decoder which ignores our pins would agree with anything. So each case is read again at least 5 times, each time with one pulse missing on one of its wires, and agrees only once sigrok's words differ. Two decoders of radio tags, `em4305` and `t55xx`, look only at pauses, so nothing changed there until 8 pulses in a row were missing, while one pulse was enough in all other 134 cases.

A library as distributions ship it is too old for some decoders, so [referee.yaml](../.github/workflows/referee.yaml) builds sigrok from source. `python3 referee.py <case>` in `test` shows all a decoder said.

## One table for many parts

48 of these cases come from one test, [test_catalogue.py](../test/test_catalogue.py), in which our chip plays a controller and a part at once on joined wires. A new part needs no new program there, only lines like these in [catalogue.py](../test/catalogue.py), with bytes on its wires and what these mean.

```
("80 d8", "Frequency: 433MHz", "Capacitance: 12.5pF"),
("82 d9", "Power management"),
("c6 47", "4.8kbps"),
```

Five programs play any part whose answers come from a host, [spi_device.s](../programs/spi_device.s), [spi3_device.s](../programs/spi3_device.s), [i2c_device.s](../programs/i2c_device.s), [onewire_device.s](../programs/onewire_device.s) and [jtag_device.s](../programs/jtag_device.s).

## What this does not show

- No real part was connected. For real ones look at [board.md](board.md) and at recordings of strangers in [signals.md](signals.md).
- In all 48 cases of this one test both ends are ours, so a mistake we made at both ends would show only through sigrok.
- A case plays typical traffic of a part and not all of its commands.
- Ten cases run faster than their protocol, `dcf77` 5,000 times, and sigrok gets a matching sample rate.
- Four decoders say no words of their own here, but hand bits to a next one.
