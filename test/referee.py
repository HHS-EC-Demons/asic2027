#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""decoders by other people read wires of our tests and have to report what a test sent

python3 referee.py          # all of them, needs sigrok-cli
python3 referee.py can      # one of them, with everything its decoder said
python3 referee.py 2/4      # second part of four
"""

import os
import pathlib
import random
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
WIRES = {f"{v}{i}": (v, i) for v in ("ui", "uo", "io") for i in range(8)}


def hexes(data):
    return [f"{b:02X}" for b in data]


def runs(data, n):
    return [data[i:i + n] for i in range(0, len(data), n)]


def can_fields(f):
    ident = [f"Identifier: {f.ident} (0x{f.ident:x})"]
    if f.ext:
        top = f.ident >> 18
        ident = [f"Identifier: {top} (0x{top:x})", f"Full Identifier: {f.ident} (0x{f.ident:x})"]
    kind = "remote" if f.remote else "data"
    return ident + [f"Remote transmission request: {kind} frame", f"Data length code: {f.length}"] + [
        f"Data byte {i}: 0x{b:02x}" for i, b in enumerate(f.data)] + ["ACK slot: ACK"]


def jtag_scan(kind, n, tdi, tdo):
    return [f"{kind} {k}: {v:0{n}b} (0x{v:x}), {n} bits" for k, v in (("TDI", tdi), ("TDO", tdo))]


def usb_data(toggle, data):
    return [f"DATA{toggle} [ " + "".join(f"{b:02X} " for b in data) + "]"]


def usb_control(addr, setup, answer=None, out=None):
    """tokens and data of one control transfer, eight bytes to a packet"""
    to = f" ADDR {addr} EP 0"
    said = ["SETUP" + to] + usb_data(0, setup)
    if out:
        said += ["OUT" + to] + usb_data(1, out)
    if not answer:
        return said + ["IN" + to] + usb_data(1, [])
    for i, part in enumerate(runs(answer, 8)):
        said += ["IN" + to] + usb_data(1 - i % 2, part)
    return said + ["OUT" + to] + usb_data(1, [])


def usb_reports(reports):
    """an idle poll, then each report and one more idle poll"""
    poll = ["IN ADDR 9 EP 1"]
    said = list(poll)
    for i, r in enumerate(reports):
        said += poll + usb_data(i % 2, r) + poll
    return said


def modbus(address, name, *lines):
    return [f"Slave ID: {address}" if address else "Broadcast message", f"Function {name}", *lines, "CRC correct"]


def cases():
    """name, test and its filter, samples per second, decoders, pattern to find, what it should give

    ... at an end of a list lets a decoder miss what comes there, or say more
    """
    import dht
    import lin
    import onewire
    import test_can
    import test_flash
    import test_midi
    import test_sbus
    import test_spdif
    import test_uart
    import test_usb
    import test_wiegand

    song = [b for wire, _ in test_midi.SONG for b in wire]
    yield ("uart", "test_uart", "tx_rate/baud=115200", 4e6, "uart:rx=uo0:baudrate=115200",
           r"uart-1: ([0-9A-F]{2})$", hexes(test_uart.sample(8, 14)))
    yield ("midi", "test_midi", "sends_song", 1e6, "uart:rx=uo0:baudrate=31250,midi",
           r"uart-1: ([0-9A-F]{2})$", hexes(song))
    first, second = test_sbus.sticks(9), test_sbus.sticks(10)
    yield ("sbus", "test_sbus", "sends_frames", 2e6,
           "uart:rx=uo0:baudrate=100000:parity=even:stop_bits=2:invert_rx=yes,sbus_futaba",
           r"sbus_futaba-1: (0x..|\d+)$",
           ["0x0f"] + [str(v) for v in first + [1, 1, 0, 0]] + ["0x00", "0x0f", str(second[0]), ...])
    data = [0x12, 0xFE, 0x80]
    yield ("lin", "test_lin", "sends_data", 1e6, "uart:rx=uo0:baudrate=19200,lin",
           r"lin-1: ((?:ID|Data|Checksum): .*)",
           [f"ID: 01 Parity: {lin.pid(1) >> 6} (ok)"] + [f"Data: 0x{b:02X}" for b in data]
           + [f"Checksum: 0x{lin.checksum([lin.pid(1)] + data):02X}", ...])
    r = random.Random(3)
    slots = [0, 255, 0x55] + [r.randint(0, 255) for _ in range(27)]
    yield ("dmx512", "test_dmx", "sender", 4e6, "uart:rx=uo0:baudrate=250000:stop_bits=2,dmx512",
           r"dmx512-1: (?:STARTCODE|DATABYTE \d+:) (\d+)$", [str(v) for v in [0] + slots] * 2)
    sent, reply = [0x00, 0xFF, 0xA5, 0x3C, 0x81], [0x9F, 0x12, 0x34, 0xE7, 0x01]
    for mode in range(4):
        yield (f"spi mode {mode}", "test_spi", f"spi_controller/mode={mode}/half=30", 2e7,
               f"spi:clk=io3:mosi=io1:miso=io2:cs=io0:cpol={mode >> 1}:cpha={mode & 1}",
               r"spi-1: ([0-9A-F]{2})$", hexes(b for pair in zip(reply, sent) for b in pair))
    yield ("i2c", "test_i2c", "i2c_controller/khz=400/stretch=7000", 1e7, "i2c:scl=io2:sda=io3",
           r"i2c-1: (Start.*|Stop|Address .*|Data .*|N?ACK)$",
           ["Start", "Address write: 50", "ACK", "Data write: 10", "ACK", "Data write: DE", "ACK",
            "Data write: AD", "ACK", "Data write: 5A", "ACK", "Stop",
            "Start", "Address write: 50", "ACK", "Data write: 11", "ACK",
            "Start repeat", "Address read: 50", "ACK", "Data read: AD", "ACK", "Data read: 5A", "NACK", "Stop",
            "Start", "Address write: 21", "NACK", "Stop"])
    r = random.Random(400)
    held = [r.getrandbits(8) for _ in range(256)]
    new = [r.getrandbits(8) for _ in range(10)]
    after = list(held)
    for i, v in enumerate(new):
        after[0x30 | (0x35 + i) & 7] = v
    text = lambda data: " ".join(hexes(data))
    yield ("i2c eeprom", "test_i2c_targets", "eeprom/khz=400", 1e7, "i2c:scl=io2:sda=io3,eeprom24xx",
           r"eeprom24xx-1: ((?:Page write|Byte write|Sequential random read) .*)",
           [f"Sequential random read (addr=FD, 5 bytes): {text(held[0xFD:] + held[:2])}",
            f"Page write (addr=35, 10 bytes): {text(new)}",
            f"Sequential random read (addr=2F, 10 bytes): {text(after[0x2F:0x39])}",
            f"Sequential random read (addr=80, 2 bytes): {text(held[0x80:0x82])}",
            "Byte write (addr=FF, 1 byte): 5C"])
    yield ("can", "test_can_send", r"sends/kbit=500/error=0.01", 2e7, "can:can_rx=ui0:nominal_bitrate=500000",
           r"can-1: ((?:Full )?Identifier: .*|Remote .*|Data (?:length|byte) .*|CRC is .*|ACK slot: .*)",
           [x for f in test_can.STD + test_can.EXT for x in can_fields(f)])
    pad = [0x91, 0x01, 0x4B, 0x46, 0x7F, 0xFF, 0x0C, 0x10]
    start = ["Reset/presence: true", "ROM command: 0xcc 'Skip ROM'"]
    yield ("1-wire", "test_onewire", "read_temperature", 2e6, "onewire_link:owr=io0,onewire_network",
           r"onewire_network-1: (.*)",
           start + ["Data: 0x44"] + start + [f"Data: 0x{b:02x}" for b in [0xBE] + pad + [onewire.crc8(pad)]])
    captured = 0b0001_00001
    yield ("jtag", "test_jtag", "jtag_host/half=60", 1e7, "jtag:tms=io0:tdi=io1:tdo=io2:tck=io3",
           r"jtag-1: (.*)", None)
    yield ("swd", "test_swd", "swd_host", 1.2e8, "swd:swclk=io2:swdio=io3", r"swd-1: (.*)", None)
    yield ("mdio", "test_mdio", "mdio_controller/half=12", 5e7, "mdio:mdc=io2:mdio=io3", r"mdio-1: (.*)", None)
    yield ("microwire", "test_microwire", "microwire_controller/half=30", 2e7,
           "microwire:cs=io0:sk=io3:si=io1:so=io2,eeprom93xx:addresssize=6:wordsize=16",
           r"eeprom93xx-1: (.*)", None)
    yield ("ps/2", "test_ps2", "ps2_host", 1e6, "ps2:clk=io2:data=io3", r"ps2-1: (.*)", None)
    yield ("nec", "test_nec_tx", "senders", 1e6, "ir_nec:ir=light0:polarity=active-low", r"ir_nec-1: (.*)", None)
    yield ("rc5", "test_rc5", "rc5", 1e6, "ir_rc5:ir=light0:polarity=active-low:protocol=extended",
           r"ir_rc5-1: (.*)", None)
    yield ("rc6", "test_rc6", "rc6", 1e6, "ir_rc6:ir=light0", r"ir_rc6-1: (.*)", None)
    yield ("sirc", "test_sirc", "both_ways", 1e6, "ir_sirc:ir=light0:polarity=active-low", r"ir_sirc-1: (.*)", None)
    yield ("wiegand", "test_wiegand", "both_roles", 1e6, "wiegand:d0=uo0:d1=uo1:active=low:bitwidth_ms=1",
           r"wiegand-1: (.*)", None)
    yield ("dali", "test_dali_ctrl", "asks_a_gear", 1e6, "dali:dali=uo0:polarity=active-low", r"dali-1: (.*)", None)
    yield ("s/pdif", "test_spdif", "sends", 1e8, "spdif:data=uo0", r"spdif-1: (.*)", None)
    yield ("ws2812", "test_ws2812", "strip", 2e7, "rgb_led_ws281x:din=uo0", r"rgb_led_ws281x-1: (#.*)", None)
    yield ("cec", "test_cec", "both_roles", 1e5, "cec:cec=io0", r"cec-1: (.*)", None)
    yield ("usb low speed", "test_usb", "keyboard_enumerates/error=0.0", 3e7,
           "usb_signalling:dp=io0:dm=io1:signalling=low-speed,usb_packet", r"usb_packet-1: ([A-Z0-9]+ .*)", None)
    yield ("usb full speed", "test_usb_fs", "keyboard_enumerates", 1.2e8,
           "usb_signalling:dp=io0:dm=io1:signalling=full-speed,usb_packet", r"usb_packet-1: ([A-Z0-9]+ .*)", None)
    yield ("sd card", "test_sdcard", "large_card/half=8", 3e7,
           "spi:cs=io0:mosi=io1:miso=io2:clk=io3,sdcard_spi", r"sdcard_spi-1: (.*)", None)
    yield ("i2s", "test_audio", "audio_controller", 2e7, "i2s:sck=io0:ws=io1:sd=io2", r"i2s-1: (.*)", None)
    yield ("dht22", "test_dht", "sensor", 1e6, "am230x:sda=io0:device=am230x", r"am230x-1: (.*)", None)
    yield ("modbus", "test_modbus", "reads_and_writes", 4e6,
           "uart:rx=uo0:tx=ui0:baudrate=115200:parity=even,modbus:scchannel=RX:cschannel=TX",
           r"modbus-1: (.*)", None)
    yield ("nes pad", "test_pads", "pad_host/bits=8", 1e6,
           "spi:cs=io0:clk=io1:miso=io2:cs_polarity=active-high,nes_gamepad", r"nes_gamepad-1: (.*)", None)
    yield ("spi flash", "test_flash", "flash_commands/prog=flash_guess/mode=0", 3e7,
           "spi:cs=io0:mosi=io1:miso=io2:clk=io3,spiflash", r"spiflash-1: (.*)", None)


def levels(file, rate):
    """bytes of 24 wires at a steady rate, from changes in a vcd file"""
    at, ids, now, out = 0, {}, {"ui": 0, "uo": 0, "io": 0}, bytearray()
    for line in open(file):
        w = line.split()
        if not w:
            continue
        if w[0] == "$var" and w[4] in now:
            ids[w[3]] = w[4]
        elif w[0][0] == "#":
            n = int(int(w[0][1:]) * rate / 1e12) - at       # times are in ps
            if n > 0:
                out += (now["ui"] | now["uo"] << 8 | now["io"] << 16).to_bytes(3, "little") * n
                at += n
        elif w[0][0] == "b" and w[1] in ids:
            now[ids[w[1]]] = int(re.sub("[xz]", "1", w[0][1:]), 2)
    return bytes(out)


def pick(raw, wires, rate):
    """one bit per wanted wire, light0 is uo0 seen by an infrared receiver"""
    cols = []
    for w in wires:
        if w == "light0":
            keep, left, col = int(30e-6 * rate), 0, bytearray()
            for v in raw[1::3]:
                left = keep if v & 1 else max(0, left - 1)
                col.append(0 if left else 1)            # low while there is light
            cols.append(col)
        else:
            v, i = WIRES[w]
            table = bytes(b >> i & 1 for b in range(256))
            cols.append(raw["ui uo io".split().index(v)::3].translate(table))
    return bytes(sum(b << i for i, b in enumerate(row)) for row in zip(*cols))


def judge(case, loud=False):
    name, module, which, rate, decoders, pattern, want = case
    with tempfile.TemporaryDirectory() as tmp:
        # quoted for make, then for sh
        env = dict(os.environ, COCOTB_TEST_MODULES=module, COCOTB_TEST_FILTER=rf"'\.{which}(/|$$)'")
        run = subprocess.run(["make", "FST=", f"SIM_BUILD={tmp}/build", f"COCOTB_RESULTS_FILE={tmp}/results.xml",
                              f"COCOTB_PLUSARGS=+pads={tmp}/pads.vcd", f"PLUSARGS=+pads={tmp}/pads.vcd"],
                             cwd=HERE, env=env, capture_output=True, text=True)
        if not os.path.exists(f"{tmp}/pads.vcd"):
            return False, name, ["no levels, " + run.stdout[-600:] + run.stderr[-300:]]
        ran = re.search(r"TESTS=\d+ PASS=\d+ FAIL=\d+", run.stdout)
        raw = levels(f"{tmp}/pads.vcd", rate)
        wires = list(dict.fromkeys(re.findall(r"=((?:ui|uo|io|light)\d)\b", decoders)))
        for i, w in enumerate(wires):
            decoders = re.sub(rf"={w}\b", f"={i}", decoders)
        pathlib.Path(tmp, "x.bin").write_bytes(pick(raw, wires, rate))
        out = subprocess.run(["sigrok-cli", "-i", f"{tmp}/x.bin", "-I",
                              f"binary:numchannels={len(wires)}:samplerate={int(rate)}", "-P", decoders],
                             capture_output=True, text=True)
    lines = (out.stdout + out.stderr).splitlines()
    got = [m[1] for m in (re.match(pattern, x) for x in lines) if m]
    ok = got == want
    head = f"{ran and ran[0]}, {len(raw) // 3} samples, {len(lines)} lines"
    if ok and not loud:
        return ok, name, [head]
    show = lines if loud else got or lines
    return ok, name, [head, f"want {want}"] + show[:400 if loud else 90]


if __name__ == "__main__":
    asked = sys.argv[1:]
    todo = [c for c in cases() if not asked or c[0] in asked]
    print(subprocess.run(["sigrok-cli", "--version"], capture_output=True, text=True).stdout)
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        results = []
        for ok, name, lines in pool.map(lambda c: judge(c, bool(asked)), todo):
            results.append(ok)
            print(f"REFEREE {name} {'agrees' if ok else 'differs'}, {lines[0]}", flush=True)
            for x in lines[1:]:
                print(f"REFEREE    {x[:300]}")
    sys.exit(f"{results.count(False)} of {len(results)} differ" if not all(results) else 0)
