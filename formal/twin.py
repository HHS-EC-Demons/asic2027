#!/usr/bin/env python3
"""proves that our chip in Hardcaml computes what our Verilog says, for any input and from any state

registers of both sides pair up by name and leave reset with one level, so equal next levels and equal
outputs hold for any length of run

usage twin.py SOURCE TWIN.v [GATES.v CELLS.lib]  with as many slots as TWIN.v has, or against gates of a finished layout
"""

import collections
import pathlib
import random
import re
import shutil
import sys
import tempfile

import equal
from equal import EVERY, TRIES, group, stop
from logic import Logic

# registers of our Hardcaml with another name in our Verilog, a wrong pair can only break a proof
NAMES = {
    "top": "reset_done rst_s  pads s0  settled s1",
    "wires": "level val  drive oe",
    "host": """sck_levels sck_s  cs_n_levels cs_s  mosi_levels mosi_s  phase ph  command cmd  bits_seen cnt
        received sh  to_send so  request$imem h_imem  request$read h_dmem_rd  request$write h_dmem_wr
        request$push h_push  request$pull h_pull  request$start h_start  request$stop h_stop
        request$register h_reg  request$poly h_poly  request$clear_irq h_irq_clr  request$address h_addr
        request$id h_id  request$data h_wdata""",
    "tape": """recorded sel  last_levels lv  clocks dt  head wr  has_mark marked  mark$word mptr
        mark$clocks moff  mark$levels mlv  mark$before mlw  pace k  now tn  fetched get  ready ev
        next_change e  play$word rd  play$clocks off  play$levels tl  play$before tw""",
    "slot": """io hr  since ago  equal_bits rc  clock_pending cd  data_pending dd  clock_drive coe
        clock_level cv  data_drive doe  data_level dv  last_bit lb  last_get ls  io_state hs  data_sent wv
        blocked w  detail wch  stream str  at_once first  port_failed rf  event_a ea  event_b eb  on_b ph
        stuffed sk  rounds n  left rem  shift dr  last_in ind  last_ck ckd  rewired swap""",
    "core": """d$valid d_v  d$register d_hreg  x$valid x_v  x$instruction x_insn  x$x x_cx  x$y x_cy
        x$reads_io x_io  x$has_word x_iok  m$valid m_v  m$y_valid m_yv  m$loads m_mem  m$target m_dst
        m$result m_res  pair cp  parent from_tid  spawned from_spawn  lead_valid lead_v  pushed wp  pulled rp
        queue_event$pushed q_in  queue_event$pulled q_out  queue_event$queue q_at  host_waits h_waits
        memory_read h_mrd  tape_read h_trd  done_ h_done  valid h_valid  data h_rdata""",
}
NAMES = {module: dict(line.split() for line in re.split(r"\s{2,}", names)) for module, names in NAMES.items()}


def ours(name):
    """what our Verilog calls a net of our Hardcaml"""
    *path, last = re.sub(r"\$binary_variant|context\$|line\$", "", name).split(".")
    word, item, bit = re.fullmatch(r"(.*?)(?:\$(\d+))?(\[\d+\])?", last).groups("")
    names = NAMES.get(re.sub(r"_\d+$", "", path[-1]) if path else "top", {})
    word = names.get(word, word.replace("$", "_")) + f"[{item}]" * bool(item) + bit
    path = [at if at == "ram" else re.sub(r"^u_slot_(\d+)$", r"slot[\1].t", f"u_{at}") for at in path]
    return ".".join([*path, word])


def verilog(folder, slots):
    with tempfile.TemporaryDirectory() as here:
        for file in pathlib.Path(folder).glob("*.v"):
            pathlib.Path(here, file.name).write_text(re.sub(r"(SLOTS = )\d+", rf"\g<1>{slots}", file.read_text()))
        return equal.source(here)


def hardcaml(folder, text):
    with tempfile.TemporaryDirectory() as here:
        shutil.copy(pathlib.Path(folder, "sram_bb.v"), here)
        pathlib.Path(here, "twin.v").write_text(text)
        net = equal.source(here)
    net.names = collections.defaultdict(list, {bit: [ours(name) for name in names] for bit, names in net.names.items()})
    net.ins = {bit: ours(name) for bit, name in net.ins.items()}
    net.outs = {ours(name): bit for name, bit in net.outs.items()}
    return net


def pair(gold, twin):
    home = {name: flop for flop, at in gold.flops.items() for name in gold.names[at.q]}
    found = {}
    for flop, at in twin.flops.items():
        homes = {home[name] for name in twin.names[at.q] if name in home}
        if len(homes) != 1:
            stop(f"{twin.names[at.q][:6]} fits {sorted(homes) or 'no register'}")
        if (flop := homes.pop()) in found:
            stop(f"{flop} has two registers")
        if gold.flops[flop].first != at.first:
            stop(f"{flop} leaves reset with another level")
        found[flop] = at
    if alone := gold.flops.keys() - found.keys():
        stop(f"{len(alone)} registers only in our Verilog, {group(sorted(alone))}")
    twin.flops = found


def exist(net, slots):
    """bits of slot numbers, each with a net which is high while such a slot exists, since any other number may read any level"""
    numbers, low = collections.defaultdict(dict), sum(1 << slot for slot in range(slots))
    for at in net.flops.values():
        for name in net.names[at.q]:
            if found := re.fullmatch(r"(u_core\.(?:d|x|from)_tid)\[(\d)\]", name):
                numbers[found[1]][int(found[2])] = at.q
    sure = {}
    for bits in numbers.values():
        sure |= dict.fromkeys(bits.values(), net.add([bits[i] for i in range(4)], low))
    return sure


def below(net, slots):
    """a slot number past our last slot counts as 0, since a second proof shows none comes up"""
    numbers = collections.defaultdict(dict)
    for at in net.flops.values():
        for name in net.names[at.q]:
            if found := re.fullmatch(r"(u_core\.(?:d|x|from)_tid)\[(\d)\]", name):
                numbers[found[1]][int(found[2])] = at.q
    for bits in numbers.values():
        pins = []
        for i in range(4):
            net.last += 1
            net.free[net.last] = net.free.pop(bits[i])
            pins.append(net.last)
        for i in range(4):
            net.made[bits[i]] = pins, sum(1 << slot for slot in range(slots) if slot >> i & 1)


def compare(gold, twin, slots=16):
    """returns how many results are equal, and which of them may stay open"""
    equal.tie(gold, twin, {})
    for net in gold, twin:
        below(net, slots)
    gold.doubt()
    for side, one, other in ("Verilog", gold, twin), ("Hardcaml", twin, gold):
        if alone := one.want.keys() - other.want.keys():
            stop(f"{len(alone)} results only in our {side}, {group(sorted(alone))}")
    opens = {name: gold.sure[net] for name, (net, _) in gold.want.items() if net in gold.sure}
    roll = random.Random(2)
    inputs = {name: equal.levels(roll) for name in equal.shared(gold, twin)}
    a, b = gold.run(inputs, EVERY, *set(opens.values())), twin.run(inputs, EVERY)
    wrong = [name for name in gold.want if (a[name] ^ b[name]) & a.get(opens.get(name), EVERY)]
    results = len(gold.want)
    print(results, "results on", TRIES, "random states,", len(wrong), "differ")
    if wrong:
        stop(group(wrong))
    if not equal.equal(gold, twin):
        stop("no proof")
    return results, opens


def stand_in(gold, net, slots):
    """our Hardcaml takes a place our Verilog has in equal.py, and gates may give any level to a memory which is off"""
    for flop, at in net.flops.items():
        net.names[at.q] += gold.names[gold.flops[flop].q]  # a layout keeps some of these on its wires
    sure, told = exist(net, slots), equal.told

    def paired(*sides):
        ends = told(*sides)
        for name, bit in net.outs.items():
            ram, _, pin = name.partition(".A_")
            if pin and not pin.startswith("MEN"):
                net.outs[name] = net.add([bit], 0b10)
                net.sure[net.outs[name]] = net.add([net.sure.get(bit, "1"), net.outs[f"{ram}.A_MEN[0]"]], 0b1000)
        return ends

    net.doubt = lambda: Logic.doubt(net, sure)
    equal.source, equal.told = lambda _: net, paired


def count(text):
    return len(set(re.findall(r"\bslot_\d+\b", text)))


def main(folder, path, *layout):
    text = pathlib.Path(path).read_text()
    slots = count(text)
    gold, twin = verilog(folder, slots), hardcaml(folder, text)
    print(slots, "slots,", len(gold.flops), "registers in our Verilog and", len(twin.flops), "in our Hardcaml")
    pair(gold, twin)
    if layout:
        stand_in(gold, twin, slots)
        return equal.main(folder, *layout)
    results, opens = compare(gold, twin, slots)
    if not equal.known(gold, opens, slots):
        stop("no proof that every level is known")
    print(f"PROVED no result ever reads a level nobody set, with {slots} slots")
    print(f"PROVED all {results} results equal, for any input and from any state, with {slots} slots")


if __name__ == "__main__":
    main(*sys.argv[1:])
