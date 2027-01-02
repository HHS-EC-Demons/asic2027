"""which signal of our source is high whenever a register may move, by name of that register"""

import re

CORE, SLOT = r"u_core\.", r"u_core\.slot\[(\d+)\]\.t\."
# one share of each bus belongs to one slot, this wide
BUSES = {"ctxs": 172, "roots": 4, "pcs": 9, "hs": 2, "dw_idx": 5, "cw_idx": 5} | dict.fromkeys(
    ("alive", "run", "rf", "fill", "late", "seen", "taped"), 1)
COUNT = range(30, 47)  # `ago` inside a context
# registers of a slot by names of their own, since wires from elsewhere have names in there too
OWN = set("""alive fill root pc late run run_o str ph first sk rf rf_o n rem ea eb dr w wch woke x y z p q hr hs hs_o pins h
             mode tape_o guard ago ls lb dv doe cv coe dd cd wv ckd ind seen swap rc dw_idx cw_idx""".split())
# these move in a slot without a thread, unless our source holds them, first two inside a context
RESTLESS, LOOSE = (19, 20), {"seen", "ckd", "ind", "swap", "w", "woke", "str", "dd", "cd"}
HOST = r"""(u_\w+\.)*(ph|cnt|cmd|sh|so|good|miso|h_imem|h_dmem_rd|h_dmem_wr|h_push|h_pull|h_start|h_stop|h_reg|h_poly|h_irq_clr
           |h_addr|h_id|h_wdata)(\[\d+\])?"""


def group(name, restless):
    """signal in front of a register, by name of its output"""
    name = name.strip().lstrip("\\").replace(" ", "")
    bit = int(found[1]) if (found := re.search(r"\[(\d+)\]$", name)) else 0
    slot = None
    if found := re.fullmatch(CORE + r"(\w+)\[\d+\]", name):
        if found[1] in BUSES:
            slot, spot = divmod(bit, BUSES[found[1]])
            if found[1] == "ctxs" and spot in COUNT:
                return f"u_core.slot[{slot}].t.counts"
            if not restless and (found[1] in LOOSE or found[1] == "ctxs" and spot in RESTLESS):
                return None
    elif found := re.fullmatch(SLOT + r"(\w+)(\[\d+\])?", name):
        if found[2] == "ago":
            return f"u_core.slot[{found[1]}].t.counts"
        if found[2] not in OWN or not restless and found[2] in LOOSE:
            return None
        slot = found[1]
    if slot is not None:
        return f"u_core.slot[{slot}].t.awake"
    if re.match(CORE + r"[wr]p\[", name):
        return "u_core.ends_move"
    if re.match(r"uo_out\[[67]\]", name):  # two outputs come from elsewhere
        return "u_host.busy" if bit == 7 else None
    if re.match(r"(u_core\.)?(u_wires\.)?(out_val|out_oe|val|oe|uo_out|uio_out|uio_oe)\b", name):
        return "u_core.levels_move"
    if re.match(CORE + r"u_tape\.dt\[", name):
        return "u_core.u_tape.dt_moves"
    if re.match(CORE + r"now\[", name) and bit > 3:
        return "u_core.now_moves"
    if re.match(CORE + r"(u_tape\.)?tn\[", name) and bit > 3:
        return "u_core.u_tape.tn_moves"
    if re.fullmatch(HOST, name, re.X):
        return "u_host.busy"
    return None
