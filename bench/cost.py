#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""what guessing costs, by finished wires of chips which lack a part of our own

python3 bench/cost.py take <chip>        takes parts out of src, see CHIPS
python3 bench/cost.py table <folder>     a row for each chip, from what .github/numbers.py printed for it
"""

import pathlib
import re
import sys

SRC = pathlib.Path(__file__).resolve().parent.parent / "src"
CHIPS = {"ours": "our chip", "tape": "no tape", "rivals": "no tape and no rivals", "claims": "no tape, no rivals and no claims"}
# for each part a file, a piece of its text or its first and last words, and what stands there without this part
PARTS = {
    "tape": [
        ("thread.v", "m_tape = mode[13]", "m_tape = 1'b0"),
        ("core.v", "y_tape = is_sys & (fn == 4'd13)", "y_tape = 1'b0"),
        ("core.v", "wire h_tape = (h_dmem_rd | h_dmem_wr) & h_addr[9];", "wire h_tape = 1'b0;"),
        ("core.v", ("  wire t_ack;\n", "assign s_tape[10:9] = {t_live, t_ok};"),
         "  wire t_ack = 1'b0;\n  wire [15:0] t_q = 16'd0;\n  assign {tl, t_was, t_live, t_ok, t_moves, t_wide, t_other} = 13'd0;\n"
         "  assign {tn, t_step} = 24'd0;\n  assign s_tape = 12'd0;"),
        ("config.json", (',\n        "u_core.u_tape.u_mem.ram"', '"orientation": "N"\n        }'), ""),
        ("config.json", (',\n    "u_core.u_tape.u_mem.ram VPWR VGND VDD! VSS!"', 'VPWR VGND VDDARRAY! VSS!"\n'), "\n"),
        ("config.json", ", [1679.5, 511, 1724.16, 710.64]]", "]"),
    ],
    "rivals": [     # no fork, and each thread is alone for good
        ("core.v", "y_fork = is_sys & (fn == 4'd1)", "y_fork = 1'b0"),
        ("core.v", "y_cut = is_sys & (fn == 4'd2)", "y_cut = 1'b0"),
        ("core.v", "y_solo = is_sys & (fn == 4'd3)", "y_solo = 1'b0"),
        ("core.v", "d_fork = d_sys & (d_fn == 4'd1)", "d_fork = 1'b0"),
        ("core.v", "wire t_solo = ~|rivals;", "wire t_solo = 1'b1;"),
        ("family.v", "solo[t] = ~|same[t];", "solo[t] = 1'b1;"),
        ("family.v", "(refute[t] & (others | lower))", "1'b0"),
        ("family.v", "(cut & ~refute[cut_id] & (cut_id != t[3:0]) & same[t][cut_id])", "1'b0"),
    ],
    "claims": [     # no event and no instruction can fail, so nothing goes to a handler
        ("thread.v", "wire bad = bad0 | bad_st;", "wire bad = 1'b0;"),
        ("thread.v", "wire gone = guard[6] & (pinx[guard[4:0]] == guard[5]);", "wire gone = 1'b0;"),
        ("thread.v", "wire stale = m_limit & is_edge & hit & (|ago[15:0]);", "wire stale = 1'b0;"),
        ("thread.v", "wire over = (m_limit & is_edge & hit & ~fire0) | stale;", "wire over = 1'b0;"),
        ("thread.v", "wire moved = is_edge & (cur[2:0] == 3'd5) & (raw ^ ls);", "wire moved = 1'b0;"),
        ("core.v", "assign x_bad  = (~b_in & is_claim & ~cond) | (x_tape & x_insn[0] & ~t_ok);", "assign x_bad = 1'b0;"),
        ("core.v", "3'd6: d_b = {c_guard, c_h};", "3'd6: d_b = 16'd0;"),
    ],
}


def take(chip):
    parts = list(PARTS)[:list(CHIPS).index(chip)]
    for file, was, now in (edit for part in parts for edit in PARTS[part]):
        path = SRC / file
        text = path.read_text()
        if isinstance(was, tuple):
            first, last = was
            at = text.index(first)
            was = text[at:text.index(last, at) + len(last)]
        assert text.count(was) == 1, f"{file} holds `{was}` {text.count(was)} times"
        path.write_text(text.replace(was, now))
    print("took out", ", ".join(parts) or "nothing")


def table(folder):
    rows = []
    for chip, name in CHIPS.items():
        path = pathlib.Path(folder) / f"{chip}.txt"
        if path.exists():
            got = {k: float(v) for v, k in re.findall(r"^(-?[\d.e+-]+) +(\w[^ ]*)$", path.read_text(), re.M)}
            rows.append((name, got))
    full = rows[0][1]["design__instance__area__stdcell"]
    print("| Chip | Cells | Area of cells | Share of our chip | Slowest clock it can take |")
    print("|---|---|---|---|---|")
    for name, got in rows:
        area = got["design__instance__area__stdcell"]
        late = got["timing__setup__ws__corner:nom_slow_1p08V_125C"]
        print(f"| {name} | {got['design__instance__count__stdcell']:,.0f} | {area:,.0f} um2 | {100 * area / full:.1f}% | {1000 / (16.666 - late):.1f} MHz |")


if __name__ == "__main__":
    {"take": take, "table": table}[sys.argv[1]](*sys.argv[2:])
