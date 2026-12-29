# SPDX-License-Identifier: Apache-2.0
"""cuts recordings of real devices for our page, and our chip has to read all of each one with its wires in every order

python3 signals/lab.py dumps sigrok-test recordings
"""

import concurrent.futures
import copy
import itertools
import json
import os
import pathlib
import random
import re
import sys
import traceback
import types

import numpy

import choose
import judge
import readers
import records
import replay

CLK = replay.CLK
BEFORE, REST = 0.2e-3, 6e-3         # seconds in which wires rest before a first change and after a last one
PAUSE = 60e-6                       # a cut lies in a pause at least this long
LATE = 0.6                          # most seconds from where a skip ends to a first change
# name on our page, recording, most seconds of it, seconds to skip, and wires if a recording has more than our page shows
CUTS = [
    ("mouse", "usb/hid/mouse/logitech_rx250/logitech_rx250_wiggle.sr", 14e-3),
    ("monitor", "i2c/edid/samsung_syncmaster203b.sr", 16e-3),
    ("controller", "i2c/wii_nunchuk/wii_nunchuk_data_button_c.sr", 12e-3),
    ("clock", "i2c/rtc_dallas_ds3231/ds3231_ex1.sr", 8e-3),
    ("radio", "spi/nrf24l01/nrf24l01-communication-tx.sr", 6e-3, 15e-3),
    ("bluetooth", "uart/panasonic_pan1321/sender_and_receiver/pan1321_JSDA_helloworld.sr", 12e-3, 0, ["tx"]),
    ("display", "spi/max7219/max7219.sr", 8e-3, 1.0),
    ("light", "i2c/rohm_bh1750/bh1750_hresolutionmode.sr", 8e-3, 20e-3),
    ("canboard", "can/microchip_mcp2515dm-bm/mcp2515dm-bm-125kbits_bus_load_100percent.sr", 12e-3),
    ("debugger", "swd/ftdi_openocd/init_write_0xabbabeeb.sr", 6e-3),
    ("temper0", "i2c/rding_temper/rding_temper_i2c_eeprom_and_sensor.sr", 12e-3, 0.1),
    ("temper1", "i2c/rding_temper/rding_temper_i2c_eeprom_and_sensor.sr", 12e-3, 0.8),
    ("temper2", "i2c/rding_temper/rding_temper_i2c_usb_led_sensor_5s.sr", 12e-3, 0.5),
    ("temper3", "i2c/rding_temper/rding_temper_i2c_usb_led_eeprom_and_sensor_5s.sr", 12e-3, 0.1),
    ("temper4", "i2c/rding_temper/rding_temper_i2c_usb_led_eeprom_and_sensor_5s.sr", 12e-3, 1.0),
    ("keys", "usb/hid/keyboard_mouse_combo/riitek_rt-mwk01/rt-mwk01.sr", 12e-3, 0.2),
]
# what our page calls each wire
PAGE = {"clk": "sck", "swclk": "clk", "swdio": "dio", "tx": "wire", "rx": "wire", "can_rx": "rx"}
PLAY = types.SimpleNamespace(play=str(replay.HERE / "obj" / "play"), kept=str(replay.HERE / "obj" / "kept"))


def changes(levels):
    return numpy.flatnonzero(levels[1:] != levels[:-1]) + 1


def cut(levels, rate, most, skip):
    """begins after a pause and ends in one, so no message is cut in two"""
    if skip:
        moved = changes(levels)
        rested = moved[1:][numpy.diff(moved) >= 2 * BEFORE * rate]
        levels = levels[rested[rested >= skip * rate][0] - int(BEFORE * rate):]
    levels = levels[:int((BEFORE + most) * rate)]
    moved = changes(levels)
    long = numpy.flatnonzero(numpy.diff(numpy.append(moved, len(levels))) >= PAUSE * rate)
    return levels[:moved[long[-1]] + int(PAUSE * rate)] if len(long) else levels


def letters(kind, words):
    """a letter for each word inside a text of at least five letters"""
    def one(w):
        byte = w >> 1 & 0xFF if kind == "i2c" else w & 0xFF
        return chr(byte) if kind in ("uart", "i2c", "spi") and w < 0x8000 and 32 <= byte < 127 else "\n"

    def text(m):
        return m[0] if len(m[0]) > 4 and re.search("[A-Za-z]{3}", m[0]) else "\n" * len(m[0])
    return [c.strip("\n") for c in re.sub(r"[^\n]+", text, "".join(map(one, words)))]


def ordered(job):
    """what our chip tells with wires in one order, about which data wire, after how long, and what is wrong with this"""
    case, levels, rate, sent, order = job
    pads = dict(zip(case.wires, order))
    moved = numpy.concatenate([[0], changes(levels)])
    late = random.Random(f"{case.path} {order}").randrange(60000)               # no two plays begin alike
    clocks = (moved * (CLK / rate)).astype("u8") + numpy.where(moved > 0, late, 0).astype("u8")
    seen = numpy.full(len(moved), 0xFF & ~sum(1 << p for p in order), "u8")     # a free pad has a pull up
    for i, pad in enumerate(order):
        seen |= (levels[moved].astype("u8") >> i & 1) << pad
    end = int((len(levels) / rate + REST) * CLK)
    told, _, _ = replay.play(PLAY, replay.frames(readers.Nine, None), numpy.column_stack([clocks, seen]), end)
    words = [w for _, w in told]
    answer, traffic = readers.Nine.read(words)
    if not answer or not any(replay.same(t, answer) for t in replay.truths(case, pads)):
        return None, (), 0, 0, f"{replay.told([answer]) if answer else 'no name'} on {order}"
    role = next((k for k, v in pads.items() if v == answer.wires.get("data") and k in sent), None)
    kept = judge.compare(sent[role or max(sent, key=lambda k: len(sent[k]))], traffic)
    fault = "" if traffic and not any(kept) else f"{kept} on {order}"
    return role if case.kind == "spi" else "any", tuple(words[2:]), told[1][0], told[-1][0], fault


def page(pool, dumps, case, most, skip):
    """a recording as our page reads it, or none if our chip gets anything wrong"""
    record = records.Record(pathlib.Path(dumps, case.path))
    levels = cut(record.window(list(case.wires.values()), BEFORE, skip + most + LATE), record.rate, most, skip)
    at = {role: i for i, role in enumerate(case.wires)}
    sent = judge.first_bits(judge.sent(case.kind, levels, record.rate, at, case.options)[0])
    orders = list(itertools.permutations(range(4), len(case.wires)))
    ran = list(pool.map(ordered, [(case, levels, record.rate, sent, order) for order in orders]))
    faults = [r[4] for r in ran if r[4]]
    words = {role: list(map(int, told)) for role, told, *_ in ran if role}
    if not faults and len({r[:2] for r in ran}) > len(words):
        faults = ["told words depend on an order of wires"]
    moved = numpy.concatenate([[0], changes(levels)])
    first, last = (max(r[i] for r in ran) / CLK * 1e3 for i in (2, 3))
    print("   ", case.kind, *case.wires, "wrong" if faults else "right", f"in {len(orders)} orders, {len(moved)} changes in",
          f"{len(levels) / record.rate * 1e3:.2f} ms, name after {first:.2f} ms, last word after {last:.2f} ms", *faults[:3])
    for role, told in words.items():
        print("   ", role, len(told), "words", " ".join(f"{w:x}" for w in told), "".join(letters(case.kind, told)))
    clocks = numpy.diff((moved * (CLK / record.rate)).astype("i8"), prepend=0)
    return None if faults else {
        "kind": case.kind, "from": case.path, "wires": [PAGE.get(role, role) for role in case.wires], "baud": case.bits() or 0,
        "mode": 2 * int(case.options.get("cpol", 0)) + int(case.options.get("cpha", 0)),
        "words": words, "letters": {role: letters(case.kind, told) for role, told in words.items()},
        "steps": numpy.column_stack([clocks, levels[moved]]).ravel().tolist()}


def main():
    dumps, tests, out = sys.argv[1:4]
    pathlib.Path(out).mkdir(exist_ok=True)
    cases, ready = {}, 0
    for c in choose.cases(dumps, tests):
        cases.setdefault(c.path, c)
    case = cases[CUTS[-1][1]] = copy.copy(cases["usb/hid/keyboard_mouse_combo/riitek_rt-mwk01/rt-mwk01_snippet.sr"])
    case.path = CUTS[-1][1]
    record = records.Record(pathlib.Path(dumps, case.path))
    levels = record.window(list(case.wires.values()), BEFORE, 2)
    for at in range(0, len(levels), int(20e-3 * record.rate)):
        words = judge.sent(case.kind, levels[at:at + int(21e-3 * record.rate)], record.rate, {role: i for i, role in enumerate(case.wires)}, case.options)[0]["any"]
        print("look", f"{at / record.rate:.3f}", " ".join(w if isinstance(w, str) else f"{w:x}" for w in words if not str(w).startswith(("frame", "address", "endpoint")) and w != 0x80a5))
    with concurrent.futures.ProcessPoolExecutor(os.cpu_count()) as pool:
        for name, path, most, *more in CUTS:
            print(name, path, flush=True)
            case, skip = cases[path], more[0] if more else 0
            if more[1:]:
                case.wires = {role: case.wires[role] for role in more[1]}
            try:
                made = page(pool, dumps, case, most, skip)
            except Exception:
                made = print("   ", traceback.format_exc()[-300:].replace("\n", " "))
            if made:
                ready += 1
                pathlib.Path(out, f"{name}.json").write_text(json.dumps(made, separators=(",", ":")))
    print(f"{ready} of {len(CUTS)} recordings are ready, {sum(f.stat().st_size for f in pathlib.Path(out).iterdir())} bytes")
    sys.exit(ready < len(CUTS))


if __name__ == "__main__":
    main()
