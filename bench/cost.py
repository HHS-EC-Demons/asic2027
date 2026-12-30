#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""what guessing costs in cells, counted on chips which lack a part of our own

python3 bench/cost.py take <chip>           takes parts out of src, see CHIPS
python3 bench/cost.py count <folder>        a row for each chip, from what bench/cost.ys wrote to <chip>.txt
"""

import pathlib
import re
import sys

SRC = pathlib.Path(__file__).resolve().parent.parent / "src"
# file, a piece of its text, and what stands there in a chip without this part
PARTS = {
    "tape": [
        ("thread.v", "m_tape = mode[13]", "m_tape = 1'b0"),
        ("core.v", "y_tape = is_sys & (fn == 4'd13)", "y_tape = 1'b0"),
        ("core.v", "wire h_tape = (h_dmem_rd | h_dmem_wr) & h_addr[9];", "wire h_tape = 1'b0;"),
        ("core.v", "wire [23:0] pin = {tl,", "wire [23:0] pin = {4'd0,"),
        ("core.v", "wire t_ack;", "wire t_ack = 1'b0;"),
        ("core.v", ".h_ack  (t_ack),", ".h_ack  (),"),
        ("core.v", ".lost   (s_tape[11]),", ".lost   (),"),
        ("core.v", ".head   (s_tape[8:0]),", ".head   (),"),
        ("core.v", "assign s_tape[10:9] = {t_live, t_ok};", "assign s_tape = 12'd0;"),
    ],
    "rivals": [     # no fork, and each thread is alone for good
        ("core.v", "y_fork = is_sys & (fn == 4'd1)", "y_fork = 1'b0"),
        ("core.v", "y_cut = is_sys & (fn == 4'd2)", "y_cut = 1'b0"),
        ("core.v", "y_solo = is_sys & (fn == 4'd3)", "y_solo = 1'b0"),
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
        ("core.v", "assign x_bad  = (x_read & is_claim & ~cond) | (x_tape & x_insn[0] & ~t_ok);", "assign x_bad = 1'b0;"),
        ("core.v", "3'd6: d_b = {c_guard, c_h};", "3'd6: d_b = 16'd0;"),
    ],
}
CHIPS = {"ours": "our chip", "tape": "no tape", "rivals": "no tape, no `fork` and no rivals", "claims": "no tape, no `fork`, no rivals and no claims"}


def take(chip):
    parts = list(PARTS)[:list(CHIPS).index(chip)]
    for file, was, now in (edit for part in parts for edit in PARTS[part]):
        path = SRC / file
        text = path.read_text()
        assert text.count(was) == 1, f"{file} holds `{was}` {text.count(was)} times"
        path.write_text(text.replace(was, now))
    print("took out", ", ".join(parts) or "nothing")


def count(folder):
    """a row for each chip, from what yosys said about each"""
    rows = []
    for chip, name in CHIPS.items():
        text = (pathlib.Path(folder) / f"{chip}.txt").read_text()
        area = float(re.findall(r"Chip area for (?:top )?module '\\\\?tt_um_hhs_asic2027': ([\d.]+)", text)[-1])
        cells = {}
        for line in text.splitlines():
            if m := re.search(r"(sg13g2_\w+|RM_IHP\w+)", line):
                n = [int(v) for v in re.findall(r"(?<![\w.])\d+(?![\w.+])", line.replace(m[1], ""))]
                if n:
                    cells[m[1]] = n[0]
        flops = sum(n for k, n in cells.items() if k.startswith(("sg13g2_df", "sg13g2_sdf")))
        rams = sum(n for k, n in cells.items() if k.startswith("RM_"))
        rows.append((name, sum(cells.values()) - rams, flops, area, rams))
    print("| Chip | Cells | Flops among these | Area of cells | Share of ours | Memories |")
    print("|---|---|---|---|---|---|")
    for name, n, flops, area, rams in rows:
        print(f"| {name} | {n:,} | {flops:,} | {area:,.0f} um2 | {100 * area / rows[0][3]:.1f}% | {rams} |")


if __name__ == "__main__":
    {"take": take, "count": count}[sys.argv[1]](*sys.argv[2:])
