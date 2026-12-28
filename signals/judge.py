# SPDX-License-Identifier: Apache-2.0
"""decoders of sigrok say what was sent, so nobody here judges his own work"""

import collections
import pathlib
import re
import subprocess
import tempfile


def sigrok(levels, rate, call, shown):
    """(class, text) of each thing a decoder says about levels of up to eight wires"""
    with tempfile.TemporaryDirectory() as tmp:
        levels.tofile(f"{tmp}/x.bin")
        out = subprocess.run(["sigrok-cli", "-i", f"{tmp}/x.bin", "-I", f"binary:numchannels=8:samplerate={int(rate)}",
                              "-P", call, "-A", shown, "--protocol-decoder-ann-class"], capture_output=True, text=True)
    return re.findall(r"^\w+-1: ([\w-]+): (.*)$", out.stdout, re.M)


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
        sent[role] = [int(t, 16) for c, t in said if c == "rx-data"]
    return sent, bad


def spi(levels, rate, at, options):
    keep = {k: v for k, v in options.items() if k in ("cpol", "cpha", "cs_polarity")}
    word = {k: v for k, v in options.items() if k == "wordsize"}
    shown = "spi=mosi-data:miso-data:warning"
    said = sigrok(levels, rate, called("spi", at, {**keep, **word}), shown)
    bad = sum(c == "warning" for c, _ in said)
    if word:                                    # bytes as they pass, whatever a word is
        said = sigrok(levels, rate, called("spi", at, keep), shown)
    return {role: [int(t, 16) for c, t in said if c == f"{role}-data"] for role in ("mosi", "miso") if role in at}, bad


def i2c(levels, rate, at, options):
    """nine bits a word with acknowledge last, and bit 9 marks a first word after a start"""
    said = sigrok(levels, rate, called("i2c", at, {"address_format": "unshifted"}),
                  "i2c=start:repeat-start:address-read:address-write:data-read:data-write:ack:nack:warning")
    out, mark, byte = [], 0, None
    for c, text in said:
        if c in ("start", "repeat-start"):
            mark, byte = 0x200, None
        elif c in ("ack", "nack") and byte is not None:
            out.append(mark | byte << 1 | (c == "nack"))
            mark, byte = 0, None
        elif c.startswith(("address", "data")):
            byte = int(text.split()[-1], 16)
    return {"sda": out}, sum(c == "warning" for c, _ in said)


# what to run for protocols whose bytes are not compared yet, classes of whole things and of errors
COUNTED = {
    "usb": ("usb_packet", "sync-err crc5-err crc16-err packet-err packet-invalid", r"^packet-(?!err|invalid)"),
    "can": ("can", "warning", "^id$"),
    "jtag": ("jtag", "", "^bitstring-tdi$"),
    "swd": ("swd", "", "^(read|write)$"),
    "ps2": ("ps2", "parity-err", "^word$"),
}


def count(kind, levels, rate, at, options):
    shown, errors, whole = COUNTED[kind]
    call = called("usb_signalling" if kind == "usb" else kind, at, options)
    if kind == "usb":
        call += ",usb_packet" + "".join(f":signalling={v}" for k, v in options.items() if k == "signalling" and v != "automatic")
    said = sigrok(levels, rate, call, shown)
    return {"any": [1 for c, _ in said if re.match(whole, c)]}, sum(c in errors.split() for c, _ in said)


def sent(kind, levels, rate, at, options):
    """what each data wire carried, and how often a decoder complains"""
    return {"uart": uart, "spi": spi, "i2c": i2c}[kind](levels, rate, at, options) if kind in ("uart", "spi", "i2c") \
        else count(kind, levels, rate, at, options)


Kept = collections.namedtuple("Kept", "missing wrong extra")


def compare(want, got):
    """how many words are missing, wrong or extra, by diff"""
    with tempfile.TemporaryDirectory() as tmp:
        for name, words in (("want", want), ("got", got)):
            pathlib.Path(tmp, name).write_text("".join(f"{w}\n" for w in words))
        out = subprocess.run(["diff", "--minimal", f"{tmp}/want", f"{tmp}/got"], capture_output=True, text=True).stdout
    missing = wrong = extra = 0
    for a, b, c, d, e in re.findall(r"^(\d+)(?:,(\d+))?([acd])(\d+)(?:,(\d+))?$", out, re.M):
        lost = int(b or a) - int(a) + 1 if c != "a" else 0
        more = int(e or d) - int(d) + 1 if c != "d" else 0
        wrong += min(lost, more)
        missing += max(0, lost - more)
        extra += max(0, more - lost)
    return Kept(missing, wrong, extra)
