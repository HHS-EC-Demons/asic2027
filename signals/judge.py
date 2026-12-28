# SPDX-License-Identifier: Apache-2.0
"""decoders of sigrok say what was sent, so nobody here judges his own work"""

import collections
import pathlib
import re
import subprocess
import tempfile


class Text(str):
    """what a decoder says, and at which sample this began"""
    at = 0


class Word(int):
    """a word as sent, and at which sample a decoder saw this"""
    at = 0


def word(text, value=None):
    w = Word(int(text.split()[-1], 16) if value is None else value)
    w.at = text.at
    return w


def sigrok(levels, rate, call, shown):
    """(class, text) of each thing a decoder says about levels of up to eight wires"""
    with tempfile.TemporaryDirectory() as tmp:
        levels.tofile(f"{tmp}/x.bin")
        said = ["sigrok-cli", "-i", f"{tmp}/x.bin", "-I", f"binary:numchannels=8:samplerate={int(rate)}",
                "-P", call, "-A", shown]
        # version 0.7.2 only names a class at log level 4
        out = subprocess.run(said + ["-l", "4"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        if out.returncode:
            why = subprocess.run(said, capture_output=True, text=True).stderr
            raise RuntimeError(f"sigrok stopped at {call}, {why[-200:]}")
    said = []
    for at, c, text in re.findall(r'^(\d+)-\d+ [\w-]+-1: ([\w-]+): "(.*?)"(?= "|$)', out.stdout, re.M):
        said.append((c, Text(text)))
        said[-1][1].at = int(at)
    return said


def called(name, wires, options):
    return ":".join([name] + [f"{k}={v}" for k, v in {**wires, **options}.items()])


def uart(levels, rate, at, options):
    sent, bad = {}, 0
    keep = {k: v for k, v in options.items() if k in ("baudrate", "data_bits", "parity", "stop_bits")}
    bits, parity = int(keep.get("data_bits", 8)), keep.get("parity", "none") not in ("none", "ignore")
    for role, wire in at.items():
        flip = {"invert_rx": options.get(f"invert_{role}", "no"), "format": "hex"}
        said = sigrok(levels, rate, called("uart", {"rx": wire}, {**keep, **flip}), "uart=rx-data:rx-warning:rx-parity-err")
        bad += sum(c != "rx-data" for c, _ in said)
        if bits + parity == 8 and parity:       # eight bits on a wire, whatever a parity bit is called
            raw = {k: v for k, v in keep.items() if k not in ("data_bits", "parity")}
            said = sigrok(levels, rate, called("uart", {"rx": wire}, {**raw, **flip}), "uart=rx-data")
        sent[role] = [word(t) for c, t in said if c == "rx-data"]
    return sent, bad


def spi(levels, rate, at, options):
    keep = {k: v for k, v in options.items() if k in ("cpol", "cpha", "cs_polarity")}
    word = {k: v for k, v in options.items() if k == "wordsize"}
    shown = "spi=mosi-data:miso-data:warning"
    said = sigrok(levels, rate, called("spi", at, {**keep, **word}), shown)
    bad = sum(c == "warning" for c, _ in said)
    if word:                                    # bytes as they pass, whatever a word is
        said = sigrok(levels, rate, called("spi", at, keep), shown)
    return {role: [word(t) for c, t in said if c == f"{role}-data"] for role in ("mosi", "miso") if role in at}, bad


def i2c(levels, rate, at, options):
    """nine bits a word with acknowledge last, and bit 9 marks a first word after a start"""
    said = sigrok(levels, rate, called("i2c", at, {"address_format": "unshifted"}),
                  "i2c=start:repeat-start:address-read:address-write:data-read:data-write:ack:nack:warning")
    out, mark, byte = [], 0, None
    for c, text in said:
        if c in ("start", "repeat-start"):
            mark, byte = 0x200, None
        elif c in ("ack", "nack") and byte is not None:
            out.append(word(text, mark | byte << 1 | (c == "nack")))
            mark, byte = 0, None
        elif c.startswith(("address", "data")) and ":" in text:         # its read or write bit has a line of its own
            byte = int(text.split()[-1], 16)
    return {"sda": out}, sum(c == "warning" for c, _ in said)


PIDS = {"OUT": 0xE1, "IN": 0x69, "SOF": 0xA5, "SETUP": 0x2D, "DATA0": 0xC3, "DATA1": 0x4B, "DATA2": 0x87, "MDATA": 0x0F,
        "ACK": 0xD2, "NAK": 0x5A, "STALL": 0x1E, "NYET": 0x96, "PRE": 0x3C, "SPLIT": 0x78, "PING": 0xB4}


def usb(levels, rate, at, options):
    """packets without checksums"""
    call = called("usb_signalling", at, options) + ",usb_packet"
    call += "".join(f":signalling={v}" for k, v in options.items() if k == "signalling" and v != "automatic")
    said = sigrok(levels, rate, call, "usb_packet=pid:framenum:addr:ep:data:sync-err:crc5-err:crc16-err:packet-invalid")
    out, bad = [], 0
    for c, text in said:
        last = text.split()[-1]
        if c == "pid" and last in PIDS:
            out.append(0x8000 | PIDS[last])
        elif c == "data":
            out.append(int(last, 16))
        elif c in ("framenum", "addr", "ep"):
            out.append({"framenum": "frame", "addr": "address", "ep": "endpoint"}[c] + f" {last}")
        else:
            bad += 1
    return {"any": out}, bad


def can(levels, rate, at, options):
    """an id with bit 15 on, then data"""
    said = sigrok(levels, rate, called("can", at, options), "can=id:full-id:data:warning")
    out = []
    for c, text in said:
        if c == "id":
            out.append(0x8000 | int(re.search(r"\d+", text)[0]))
        elif c == "full-id":
            out[-1:] = [f"long id {re.search(r'[0-9]+', text)[0]}"]
        elif c == "data":
            out.append(int(text.split()[-1], 16))
    return {"any": out}, sum(c == "warning" for c, _ in said)


def first_bits(sent):
    """same words, but of a long id only its first 11 bits with bit 14 on, since programs/nine.s tells no more"""
    return {k: [0xC000 | int(w[8:]) >> 18 if str(w).startswith("long id ") else w for w in words] for k, words in sent.items()}


def jtag(levels, rate, at, options):
    """first 32 bits after each reset, which are an id if first of these is high, and every scan"""
    out, scans, fresh = [], [], False
    for c, text in sigrok(levels, rate, called("jtag", at, options), "jtag=test-logic-reset:bitstring-tdo"):
        if c == "test-logic-reset":
            fresh = True
            continue
        m = re.match(r"[DI]R TDO: ([01]+)", text)
        if m:
            scans.append(m[1])
        if m and fresh and text[0] == "D" and len(m[1]) >= 32 and m[1][-1] == "1":
            v = int(m[1], 2)
            out += [v & 0xFFFF, v >> 16 & 0xFFFF]
        fresh = False
    return {"any": out, "scans": scans}, 0


def swd(levels, rate, at, options):
    """data of reads and writes, low half first"""
    out = []
    for _, text in sigrok(levels, rate, called("swd", at, options), "swd=data"):
        v = int(text, 16)
        out += [word(text, v & 0xFFFF), word(text, v >> 16)]
    return {"any": out}, 0


def ps2(levels, rate, at, options):
    said = sigrok(levels, rate, called("ps2", at, options), "ps2=word:parity-err")
    return {"any": [word(t) for c, t in said if c == "word"]}, sum(c != "word" for c, _ in said)


def sent(kind, levels, rate, at, options):
    """what each data wire carried, and how often a decoder complains"""
    return {"uart": uart, "spi": spi, "i2c": i2c, "usb": usb, "can": can, "jtag": jtag, "swd": swd, "ps2": ps2}[kind](
        levels, rate, at, options)


Kept = collections.namedtuple("Kept", "missing wrong extra early")


def compare(want, got):
    """how many words are missing, wrong or extra, by diff, and how many of all missing ones came before a first told word"""
    want, got = ([f"{w}" for w in words] for words in (want, got))
    with tempfile.TemporaryDirectory() as tmp:
        for name, words in (("want", want), ("got", got)):
            pathlib.Path(tmp, name).write_text("".join(f"{w}\n" for w in words))
        out = subprocess.run(["diff", "--minimal", f"{tmp}/want", f"{tmp}/got"], capture_output=True, text=True).stdout
    missing = wrong = extra = early = 0
    whole = True                                # only gaps so far
    for a, b, c, d, e in re.findall(r"^(\d+)(?:,(\d+))?([acd])(\d+)(?:,(\d+))?$", out, re.M):
        lost = int(b or a) - int(a) + 1 if c != "a" else 0
        more = int(e or d) - int(d) + 1 if c != "d" else 0
        wrong += min(lost, more)
        missing += max(0, lost - more)
        extra += max(0, more - lost)
        whole = whole and c == "d"
        # our first words may also be equal words sent right before this gap ends, and then all of this came before
        end, told = int(b or a), int(d)
        if a == "1" or whole and want[end - told:end] == got[:told]:
            early = missing
    return Kept(missing, wrong, extra, early)
