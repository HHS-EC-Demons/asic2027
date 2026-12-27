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

    ... at an end of a list lets a decoder say more there
    a slow signal which a test runs faster has a pair of rates, samples to take and samples to report
    """
    import dht
    import lin
    import onewire
    import test_aud
    import test_avr_pdi
    import test_cjtag
    import test_mcs48
    import test_sdmode
    import test_can
    import test_flash
    import test_midi
    import test_parallel
    import test_sbus
    import test_sle44xx
    import test_spdif
    import test_swim
    import test_tlc5620
    import test_uart
    import test_usb
    import test_wiegand
    import test_xy2_100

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
            # a write cut off by a new start, then one byte read
            f"Sequential random read (addr=80, 3 bytes): 01 02 {held[0x82]:02X}",
            f"Sequential random read (addr=80, 2 bytes): {text(held[0x80:0x82])}",
            "Byte write (addr=FF, 1 byte): 5C"])
    yield ("can", "test_can_send", r"sends/kbit=500/error=0.01", 2e7, "can:can_rx=ui0:nominal_bitrate=500000",
           r"can-1: ((?:Full )?Identifier: .*|Remote .*|Data (?:length|byte) .*|CRC is .*|ACK slot: .*)",
           # this decoder looks for data after a remote frame, so it gets lost there
           [x for f in test_can.STD + test_can.EXT if not f.remote for x in can_fields(f)] + [...])
    pad = [0x91, 0x01, 0x4B, 0x46, 0x7F, 0xFF, 0x0C, 0x10]
    start = ["Reset/presence: true", "ROM command: 0xcc 'Skip ROM'"]
    yield ("1-wire", "test_onewire", "read_temperature", 2e6, "onewire_link:owr=io0,onewire_network",
           r"onewire_network-1: (.*)",
           start + ["Data: 0x44"] + start + [f"Data: 0x{b:02x}" for b in [0xBE] + pad + [onewire.crc8(pad)]])
    captured = 0b0001_00001
    yield ("jtag", "test_jtag", "jtag_host/half=60", 5e7, "jtag:tms=io0:tdi=io1:tdo=io2:tck=io3",
           r"jtag-1: ([ID]R T.*)",
           jtag_scan("DR", 64, 0, 0x4BA00477 << 32 | 0x06433041)
           + jtag_scan("IR", 9, 0x1FF, captured) + jtag_scan("DR", 18, 0x2BEEF, 0x2BEEF << 2 & 0x3FFFF)
           + jtag_scan("DR", 1, 1, 0)
           + jtag_scan("IR", 9, 2 << 5 | 31, captured) + jtag_scan("DR", 33, 0, 0x4BA00477 << 1)
           + jtag_scan("IR", 9, 15 << 5 | 3, captured) + jtag_scan("DR", 19, 0x15A5A | 1 << 18, 0)
           + jtag_scan("DR", 19, 0, 0x15A5A)
           + jtag_scan("IR", 9, 8 << 5 | 31, captured) + jtag_scan("DR", 33, 0xCAFEF00D << 1, 0))
    yield ("swd", "test_swd", "swd_host/clocks=0", 1.2e8, "swd:swclk=io2:swdio=io3", r"swd-1: (.*)",
           ["LINERESET", "IDCODE", "NOREPLY", "LINERESET", "JTAG->SWD", "LINERESET", "IDCODE", "OK", "0x0bc11477",
            "W CTRL/STAT", "OK", "0x50000000", "R CTRL/STAT", "OK", "0xf0000000", "W AP4", "OK", "0x20000001",
            "W APc", "OK", "0xffffffff", "R AP4", "OK", "0x00000000", "R APc", "OK", "0x20000001",
            "RDBUFF", "OK", "0xffffffff"] + ["W AP0", "WAIT"] * 3 + ["W AP0", "OK", "0x12345678"]
           + ["R AP0", "WAIT"] * 20 + ["R AP0", "FAULT", "W AP0", "FAULT", "W ABORT", "OK", "0x0000001e",
                                       "R AP0", "OK", "0xffffffff", "RDBUFF", "OK", "0x12345678", ...])
    phy = [(i * 0x1357 + 0x8001) & 0xFFFF for i in range(32)]
    yield ("mdio", "test_mdio", "mdio_controller/half=12", 5e7, "mdio:mdc=io2:mdio=io3",
           r"mdio-1: ((?:ADDR: .... )?(?:READ: |WRITE:) .*)",
           ["WRITE: BEEF PHYAD: 09 REGAD: 04", "READ:  BEEF PHYAD: 09 REGAD: 04",
            f"READ:  {phy[31]:04X} PHYAD: 09 REGAD: 31", "READ:  FFFF PHYAD: 10 REGAD: 04 ERROR",
            "ADDR: C000 WRITE: 1234 PRTAD: 09 DEVAD: 01", "ADDR: C000 READ:  1234 PRTAD: 09 DEVAD: 01",
            "ADDR: C001 READ:  8765 PRTAD: 09 DEVAD: 01", "ADDR: C001 READ:  8765 PRTAD: 09 DEVAD: 01"])
    word = [(i * 1021 + 77) & 0xFFFF for i in range(64)]
    read = lambda a, v: ["Read word", f"Address: 0x{a:04x}", f"Data: 0x{v:04x}"]
    write = lambda a, v: ["Write word", f"Address: 0x{a:04x}", f"Data: 0x{v:04x}"]
    yield ("microwire", "test_microwire", "microwire_controller/half=30", 2e7,
           "microwire:cs=io0:sk=io3:si=io1:so=io2,eeprom93xx:addresssize=6:wordsize=16",
           r"eeprom93xx-1: ((?:Read|Erase|Write) .*|Address: .*|Data: .*)",
           read(0, word[0]) + read(63, word[63]) + read(21, word[21]) + write(5, 0x1234) + read(5, word[5])
           + ["Write enable"] + write(5, 0xA5C3) + read(5, 0xA5C3)
           + ["Erase word", "Address: 0x0006"] + read(6, 0xFFFF) + read(7, word[7])
           + ["Write all memory", "Data: 0x0ff1"] + read(40, 0x0FF1) + ["Write disable"])
    # bytes from a host come after these, which this decoder does not know
    yield ("ps/2", "test_ps2", "ps2_device", 1e6, "ps2:clk=io2:data=io3", r"ps2-1: (Data: .*|Parity .*)",
           ["Data: 1c", "Parity OK", "Data: e0", "Parity OK", ...])
    yield ("nec", "test_nec_tx", "senders", 1e6, "ir_nec:ir=light0:polarity=active-low",
           r"ir_nec-1: ((?:Address|Command)#?: .*)",
           ["Address: 0x04", "Address#: 0xFB", "Command: 0x16", "Command#: 0xE9"])
    yield ("rc5", "test_rc5", "rc5", 1e6, "ir_rc5:ir=light0:polarity=active-low:protocol=extended",
           r"ir_rc5-1: (CMD\[6\]#: \d|Togglebit: \d|Address: \d+|Command: \d+)",
           [x for w in (0x1175, 0x0AAA) for x in (
               f"CMD[6]#: {w >> 12}", f"Togglebit: {w >> 11 & 1}", f"Address: {w >> 6 & 31}",
               f"Command: {(1 - (w >> 12)) << 6 | w & 63}")])
    yield ("rc6", "test_rc6", "rc6", 1e6, "ir_rc6:ir=light0:polarity=active-low", r"ir_rc6-1: ((?:Address|Data): ..)",
           ["Address: 04", "Data: A5", "Address: FF", "Data: 00"])
    yield ("sirc", "test_sirc", "both_ways", 1e6, "ir_sirc:ir=light0:polarity=active-low",
           r"ir_sirc-1: ((?:Command|Address): .*)",
           [x for v in (0x0B5, 0x7F80) for x in (f"Command: 0x{v & 127:02X}", f"Address: 0x{v >> 7:02X}")])
    yield ("wiegand", "test_wiegand", "both_roles", 1e6, "wiegand:d0=uo0:d1=uo1:active=low:bitwidth_ms=1",
           r"wiegand-1: (\d+ bits .*)",
           ["26 bits " + "".join(map(str, test_wiegand.to_bits(*card))) for card in ((0xFF, 0xFFFE), (0x5A, 0x1C37))])
    yield ("dali", "test_dali_ctrl", "asks_a_gear", 1e6, "dali:dali=uo0:polarity=active-low",
           r"dali-1: (Raw data: .*|Short address: .*|Command: .*)",
           ["Raw data: 0B", "Raw data: A0", "Short address: 5", "Command: 160 (Query Level)"])
    tone = [f"Audio 0x{v << 8:x}" for pair in test_spdif.tone(200) for v in pair]
    yield ("s/pdif", "test_spdif", "sends", 1e8, "spdif:data=uo0", r"spdif-1: (Audio 0x.*)", [..., *tone, ...])
    r = random.Random(3)
    strips = [[r.randrange(256) for _ in range(180)], [0xFF, 0x00] * 90, [0xA5] * 9]
    yield ("ws2812", "test_ws2812", "strip/.*size=3.*", 2e7, "rgb_led_ws281x:din=uo0",
           r"rgb_led_ws281x-1: (#.*)",
           [f"#{red:02x}{green:02x}{blue:02x}" for f in strips for green, red, blue in runs(f, 3)])
    yield ("cec", "test_cec", "both_roles", 1e5, "cec:cec=io0", r"cec-1: (0x..|EOM=.)$",
           ["0x04", "EOM=N", "0x36", "EOM=Y"])

    device, config, keys = list(test_usb.DEVICE), list(test_usb.CONFIG), list(test_usb.KEYS)
    reports = [2, 0, 0x0B, 0, 0, 0, 0, 0], [0] * 8, [0xFF] * 8
    light = usb_control(9, [0x21, 9, 0, 2, 0, 0, 1, 0], out=[2]) + usb_reports(reports)
    begin = usb_control(0, [0x80, 6, 0, 1, 0, 0, 8, 0], device[:8]) + usb_control(0, [0, 5, 9, 0, 0, 0, 0, 0])
    yield ("usb low speed", "test_usb", "keyboard_enumerates/error=0.0", 3e7,
           "usb_signalling:dp=io0:dm=io1:signalling=low-speed,usb_packet", r"usb_packet-1: ([A-Z0-9]+ .*)",
           begin + usb_control(9, [0x80, 6, 0, 1, 0, 0, 18, 0], device)
           + usb_control(9, [0x80, 6, 0, 2, 0, 0, 9, 0], config[:9])
           + usb_control(9, [0x80, 6, 0, 2, 0, 0, 255, 0], config)
           + usb_control(9, [0x80, 8, 0, 0, 0, 0, 1, 0], [0]) + usb_control(9, [0, 9, 1, 0, 0, 0, 0, 0])
           + usb_control(9, [0x80, 8, 0, 0, 0, 0, 1, 0], [1]) + usb_control(9, [0x80, 0, 0, 0, 0, 0, 2, 0], [0, 0])
           + usb_control(9, [0x21, 10, 0, 0, 0, 0, 0, 0])
           + usb_control(9, [0x81, 6, 0, 0x22, 0, 0, 63, 0], keys) + light)
    yield ("usb full speed", "test_usb_fs", "keyboard_enumerates/error=0.0025/jitter=9000.*", 1.2e8,
           "usb_signalling:dp=io0:dm=io1:signalling=full-speed,usb_packet", r"usb_packet-1: ([A-Z0-9]+ .*)",
           begin + [f"SOF {3 << 7 | 0x55}"] + usb_control(9, [0x80, 6, 0, 1, 0, 0, 18, 0], device)
           + usb_control(9, [0x80, 6, 0, 2, 0, 0, 255, 0], config) + usb_control(9, [0, 9, 1, 0, 0, 0, 0, 0])
           + usb_control(9, [0x80, 8, 0, 0, 0, 0, 1, 0], [1])
           + usb_control(9, [0x81, 6, 0, 0x22, 0, 0, 63, 0], keys) + light)
    block = lambda n: ["CMD17", str([(n * 7 + i * 13 + (i >> 8)) & 255 for i in range(512)])]
    yield ("sd card", "test_sdcard", "large_card/half=8", 3e7, "spi:cs=io0:mosi=io1:miso=io2:clk=io3,sdcard_spi",
           r"sdcard_spi-1: (?:Command: (A?CMD\d+)|Block data: (.*))",
           ["CMD0", "CMD8", "CMD59", "CMD55", "ACMD41", "CMD55", "ACMD41", "CMD58"] + block(0) + ["CMD17", ...])
    r = random.Random(32 + 1250)
    played = [r.getrandbits(16) for _ in range(64)]
    yield ("i2s", "test_audio", "audio_controller/shape=0", 2e7, "i2s:sck=io0:ws=io1:sd=io2", r"i2s-1: (\w+ channel: .*)",
           [f"{('Left', 'Right')[i % 2]} channel: {v:08x}" for i, v in enumerate(played)] + [...])
    yield ("dht22", "test_dht", "sensor", 1e6, "am230x:sda=io0:device=am230x",
           r"am230x-1: (Byte: .*|Humidity: .*|Temperature: .*|Checksum: .*)",
           [x for a, b, rh, t in ((652, 351, "65.2", "35.1"), (0xFF, 0x8065, "25.5", "-10.1")) for y in [
               [f"Byte: 0x{v:02x}" for v in dht.frame(a, b)]] for x in (
                   *y[:2], f"Humidity: {rh} %", *y[2:4], f"Temperature: {t} \u00b0C", y[4], "Checksum: OK")])
    holding, single, many = "3: Read Holding Registers", "6: Write Single Register", "16: Write Multiple Registers"
    put = modbus(17, single, "Address 0x9", "Register Value 0xBEEF")
    yield ("modbus", "test_modbus", "reads_and_writes", 4e6,
           "uart:rx=uo0:tx=ui0:baudrate=115200:parity=even,modbus:scchannel=RX:cschannel=TX", r"modbus-1: (.*?)(?: / \d+)?$",
           modbus(17, holding, "Start at address 0x3E", "Read 2 units of data")
           + modbus(17, holding, "Byte count: 4", "0x103E", "0x103F") + put + put
           + modbus(17, many, "Start at address 0xA", "Write 2 Registers", "Byte count: 4",
                    "Value 0x0", "Value 0xFF", "Value 0xA5", "Value 0x5A")
           + modbus(17, many, "Start at address 0xA", "Write 2 Registers")
           + modbus(0, single, "Address 0x1", "Register Value 0x7777"))
    names, r = ("A", "B", "Select", "Start", "North", "South", "West", "East"), random.Random(8)
    held = [r.getrandbits(8) for _ in range(4)]
    yield ("nes pad", "test_pads", "pad_host/bits=8", 1e6, "spi:clk=io1:miso=io2:cpol=1,nes_gamepad",
           r"nes_gamepad-1: (.*)", [" + ".join(n for i, n in enumerate(names) if v << i & 128) for v in held])
    r = random.Random(25)
    data = [r.getrandbits(8) for _ in range(256)]
    done = list(data)
    done[0xFE], done[0xFF], done[0] = 0xA1, 0xB2, 0xC3
    line = lambda name, at, d: f"{name} (addr 0x{at:06x}, {len(d)} bytes): " + " ".join(f"{b:02x}" for b in d)
    near = test_flash.around
    yield ("spi flash", "test_flash", "flash_commands/prog=1/mode=0", 3e7,
           "spi:cs=io0:mosi=io1:miso=io2:clk=io3,spiflash",
           r"spiflash-1: ((?:Read data|Fast read data|Page program) \(addr .*)",
           [line("Read data", 0xFE, near(data, 0xFE, 4)), line("Read data", 0x123455, near(data, 0x55, 3)),
            line("Fast read data", 0x81, near(data, 0x81, 3)), line("Page program", 0x10, [0xA1]),
            line("Page program", 0xFE, [0xA1, 0xB2, 0xC3]), line("Read data", 0xFD, near(done, 0xFD, 5)),
            line("Page program", 0x20, [0]), line("Fast read data", 0x20, [done[0x20]]),
            line("Read data", 0x33, near(done, 0x33, 2)), line("Fast read data", 0x7F, near(done, 0x7F, 2))])
    yield ("tlc5620", "test_tlc5620", "tlc5620_controller/half=30", 2e7, "tlc5620:clk=uo0:data=uo1:load=uo2:ldac=uo3",
           r"tlc5620-1: (DAC select: .*|Gain: .*|DAC value: .*|Falling edge on LDAC)$",
           [x for w in test_tlc5620.orders(30) for x in (
               f"DAC select: DAC{'ABCD'[w >> 9 & 3]}", f"Gain: x{1 + (w >> 8 & 1)}", f"DAC value: {w & 255}",
               *["Falling edge on LDAC"] * (w < test_tlc5620.HOLD))])
    # a position of 0 looks like one bit, so none is in this part
    yield ("xy2-100", "test_xy2_100", "xy2_100_sender/half=15", 2e7, "xy2-100:clk=io0:sync=io1:data=io2",
           r"xy2-100-1: (16 bit Position Frame|OK|-\d+|\d\d+)$",
           [..., *(x for v, _ in test_xy2_100.points(15, 12)[1:8] for x in (
               "16 bit Position Frame", "OK", str(v - 65536 * (v >> 15)))), ...])
    # status moves 50 ns after a rising clk, where this decoder reads
    yield ("xy2-100 status", "test_xy2_100", "xy2_100_receiver/khz=1980", 1e8,
           "xy2-100:clk=ui0:sync=ui1:data=ui2:status=uo0", r"xy2-100-1: (Status 0x.*)",
           [..., *[f"Status 0x{(0x2A5 << 10 | 0x133) >> 1:X}"] * 12, ...])
    r = random.Random(1)
    held = [r.getrandbits(8) for _ in range(128)]
    read = lambda a, v: [f"addr: {a:02X}", "CB: 00", f"read: {a:02X}", "read", f"{v:02X}"]
    write = lambda a, v: [f"addr: {a:02X}", "CB: 01", f"data: {v:02X}", f"Write to {a:02X}: {v:02X}"]
    # its decoder reads 6 samples after clk falls at these rates, 3 us, and a memory needs up to 2.5 us
    yield ("sda2506", "test_sda2506", "sda2506_controller/prog=1", (2e6, 4e5), "sda2506:clk=io3:d=io1:ce=io0",
           r"sda2506-1: ((?:addr|CB|read|data|Erase): ..|read|Write to .*|[0-9A-F]{2})$",
           read(0, held[0]) + read(127, held[127]) + read(85, held[85]) + ["addr: 05", "CB: 01", "Erase: 05"]
           + read(5, 0xFF) + write(5, 0xA5) + read(5, 0xA5) + write(6, 0x3C) + read(6, held[6] & 0x3C)
           + write(7, 0) + read(7, 0) + write(8, 0xFF) + read(8, held[8]) + read(4, held[4]))
    yield ("parallel", "test_parallel", "parallel_sender/half=2", 1.2e8,
           "parallel:clk=uo0:" + ":".join(f"d{i}=io{i}" for i in range(8)) + ":rst=uo1:reset_polarity=high-active",
           r"parallel-1: ([0-9a-f]{2})$",
           [f"{b:02x}" for b in test_parallel.EDGES + test_parallel.sample(2, 256) + test_parallel.sample(1, 32)])
    yield ("aud", "test_aud", "aud_trace/high=3", 1e8,
           "aud:audck=uo0:naudsync=uo1:audata3=uo5:audata2=uo4:audata1=uo3:audata0=uo2",
           r"aud-1: (0x[0-9A-F]{8})$", [f"0x{a:08X}" for a in test_aud.EDGES + test_aud.branches(3, 30)])
    card, code = test_sle44xx.content(1), (0x12, 0x34, 0x56)
    out = lambda data: "Outgoing: " + " ".join(f"{b:02x}" for b in data)
    took = lambda n: f"{n + 1} clocks, I/O 1"         # a stop counts as one more there
    yield ("sle44xx", "test_sle44xx", "sle44xx_reader", 1e7, "sle44xx:rst=uo0:clk=uo1:io=io0",
           r"sle44xx-1: (Answer To Reset: .. .. .. ..|(?:read|compare|update|write) .*|Outgoing: .*)$"
           r"|sle44xx-1: Processing: .* ms, (.*)",
           ["Answer To Reset: a2 13 10 91", "read main memory, addr f8", out(card[0xF8:]),
            "read main memory, addr 20", out(card[0x20:0x23]), "read security memory", out([7, 0, 0, 0]),
            "update main memory, addr 40, data 00", took(2), "update security memory, addr 00, data 03", took(9)]
           + [x for i, v in enumerate(code) for x in (
               f"compare verification data, addr {i + 1:02x}, data {v:02x}", took(2))]
           + ["update security memory, addr 00, data ff", took(9), "read security memory", out((7, *code)),
              f"write protection memory, addr 05, data {card[5]:02x}", took(9),
              "read protection memory, addr 00", out([0xDF, 0xFF, 0xFF, 0xFF]),
              "update main memory, addr 05, data 99", took(2), "update main memory, addr 41, data c3", took(255),
              "read main memory, addr 41", out([0xC3])])
    yield ("swim", "test_swim", "swim_host/rate=1.05", 2e7, "swim:swim=io0",
           r"swim-1: (enter sequence|synchronization frame|system reset|(?:read|write) on-the-fly|byte count 0x..|"
           r"address 0x.{6}|0x..|n?ack)$", test_swim.heard())
    yield ("avr_pdi", "test_avr_pdi", "pdi_host/half=30", 1e7, "avr_pdi:reset=uo0:data=io0",
           r"avr_pdi-1: ((?:LDS|LD|STS|ST|LDCS|REPEAT|STCS|KEY) .*)$",
           [x for _, _, names in test_avr_pdi.script() for x in names])
    again = 0, 32, 0, test_cjtag.IDCODE
    for name, test, rate, on, times in (("cjtag", "cjtag_host/half=60", 1e7, "cjtag:tckc=uo0:tmsc=io0", 1),
                                        ("cjtag tap", "cjtag_tap/mhz=1", 1e8, "cjtag:tckc=ui0:tmsc=io0", 2),
                                        ("cjtag tap wires", "cjtag_tap/mhz=1", 1e8,
                                         "jtag:tdi=uo2:tdo=ui1:tck=uo0:tms=uo1", 2)):
        yield (name, "test_cjtag", test, rate, on, r"c?jtag-1: ([DI]R TD[IO]: .*)$",
               [x for kind, n, v, got in [*test_cjtag.scans(), *[again] * times]
                for x in jtag_scan("IR" if kind else "DR", n, v, got)])
    bus = ":".join(f"d{i}=io{i}" for i in range(8))
    yield ("mcs48", "test_mcs48", "mcs48_cpu", 1e8, f"mcs48:ale=uo0:psen=uo1:{bus}:a8=uo2:a9=uo3:a10=uo4:a11=uo5",
           r"mcs48-1: (.*)", [f"{a:04X}:{v:02X}" for a, v in test_mcs48.fetched()])
    yield ("mcs48 memory", "test_mcs48", "mcs48_mem/mhz=2", 1e8,        # a11 is a free pin which rests high
           f"mcs48:ale=ui1:psen=ui2:{bus}:a8=ui0:a9=ui3:a10=ui4:a11=uo5",
           r"mcs48-1: (.*)", [f"{a | 0x800:04X}:{v:02X}" for a, v in test_mcs48.answered()] + [...])
    yield ("sdcard_sd", "test_sdmode", "sdmode_host/half=3", 5e7, "sdcard_sd:cmd=io4:clk=io5",
           r"sdcard_sd-1: ((?:Argument|CRC): 0x.*|Response: .*|A?CMD\d+ .*)$", list(test_sdmode.heard()))


def agree(got, want):
    if want[0] is ...:
        return "\n".join(want[1:-1]) + "\n" in "\n".join(got) + "\n"
    if want[-1] is ...:
        return got[:len(want) - 1] == want[:-1]
    return got == want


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
            v = w[0][1:]
            now[ids[w[1]]] = int(re.sub("[xz]", "1", v.rjust(8, v[0] if v[0] in "xz" else "0")), 2)
    return bytes(out + out[-3:] * int(5e-3 * rate))         # some decoders end a frame by silence


def pick(raw, wires, rate):
    """one bit per wanted wire, light0 is uo0 seen by an infrared receiver"""
    cols = []
    for w in wires:
        if w == "light0":
            keep, left, dark, col = int(30e-6 * rate), 0, False, bytearray()
            for v in raw[1::3]:
                dark |= not v & 1               # outputs are high until a program starts
                left = keep if v & dark else max(0, left - 1)
                col.append(0 if left else 1)            # low while there is light
            cols.append(col)
        else:
            v, i = WIRES[w]
            table = bytes(b >> i & 1 for b in range(256))
            cols.append(raw["ui uo io".split().index(v)::3].translate(table))
    if len(cols) > 8:
        return b"".join(sum(b << i for i, b in enumerate(row)).to_bytes(2, "little") for row in zip(*cols))
    return bytes(sum(b << i for i, b in enumerate(row)) for row in zip(*cols))


def judge(case, loud=False):
    name, module, which, rate, decoders, pattern, want = case
    rate, told = rate if isinstance(rate, tuple) else (rate, rate)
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
                              f"binary:numchannels={len(wires)}:samplerate={int(told)}", "-P", decoders],
                             capture_output=True, text=True)
        if "no attribute 'samplerate'" in out.stdout + out.stderr:      # only a session file tells a rate early
            subprocess.run(["sigrok-cli", "-i", f"{tmp}/x.bin", "-I",
                            f"binary:numchannels={len(wires)}:samplerate={int(told)}", "-o", f"{tmp}/x.sr"])
            out = subprocess.run(["sigrok-cli", "-i", f"{tmp}/x.sr", "-P", decoders],
                                 capture_output=True, text=True)
    lines = (out.stdout + out.stderr).splitlines()
    got = [next(filter(None, m.groups())) for m in (re.match(pattern, x) for x in lines) if m]
    ok = agree(got, want)
    head = f"{ran and ran[0]}, {len(raw) // 3} samples, {len(lines)} lines"
    if ok and not loud:
        return ok, name, [head]
    if loud or not got:
        return ok, name, [head, f"want {want}"] + lines[:None if loud else 400]
    at = next((i for i, (a, b) in enumerate(zip(got, want)) if a != b), min(len(got), len(want)))
    return ok, name, [head, f"{len(got)} for {len(want)}, first other at {at}", f"got  {got[max(0, at - 3):at + 12]}",
                      f"want {want[max(0, at - 3):at + 12]}"]


if __name__ == "__main__":
    asked = sys.argv[1:]
    todo = list(cases())
    if asked and re.fullmatch(r"\d/\d", asked[0]):
        part, parts = map(int, asked.pop().split("/"))
        todo = todo[part - 1::parts]
    todo = [c for c in todo if not asked or c[0] in asked]
    if left := set(asked) - {c[0] for c in todo}:
        sys.exit(f"no case is named {', '.join(left)}, look in cases() for names")
    print(subprocess.run(["sigrok-cli", "--version"], capture_output=True, text=True).stdout)
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        results = []
        for ok, name, lines in pool.map(lambda c: judge(c, bool(asked)), todo):
            results.append(ok)
            print(f"REFEREE {name} {'agrees' if ok else 'differs'}, {lines[0]}", flush=True)
            for x in lines[1:]:
                print(f"REFEREE    {x[:300]}")
    sys.exit(f"{results.count(False)} of {len(results)} differ" if not all(results) else 0)
