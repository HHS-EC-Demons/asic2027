#!/usr/bin/env python3
"""plant one bug at a time and check that some proof fails"""

import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

BUGS = [
    # name, file, old text, new text
    ("pins before alone", "thread.v", "assign dw = alive & act &", "assign dw = alive &"),
    ("clock before alone", "thread.v", "assign cw = alive & act &", "assign cw = alive &"),
    ("dead copy still drives", "thread.v", "assign dw = alive & act &", "assign dw = act &"),
    ("wrong guess kept", "thread.v", "dd <= (dd | drv_d) & ~act & ~fell;", "dd <= (dd | drv_d) & ~act;"),
    ("rivals reach pins", "core.v", "act = solo & (~taped", "act = (~taped"),
    ("tape reaches pins", "core.v", "act = solo & (~taped | {N{t_live}})", "act = solo"),
    ("last guess keeps its change", "thread.v", "wire fell = live_on & ~solo;", "wire fell = 1'b0;"),
    ("push before alone", "core.v", "y_push | y_pull | y_pin |", "y_pull | y_pin |"),
    ("irq before alone", "core.v", "y_spawn | y_irq | y_solo", "y_spawn | y_solo"),
    ("store before alone", "core.v", "((is_st & ~own) | y_push", "(y_push"),
    ("private store elsewhere", "core.v", "{1'b1, x_tid, ea[3:0]}", "{1'b1, ea[7:0]}"),
    ("fork lets tape run", "core.v", "{3{~(busy | took | h_stop | (h_start & f_ok) | f_after)}}", "3'd7"),
    ("host kept from memory", "core.v", " & ~h_waits;", ";"),
    ("waiting host forgotten", "core.v", "h_waits <= h_data & x_mem;", "h_waits <= 1'b0;"),
    ("last slot never gets a turn", "core.v", "(|after) ? after : want", "want"),
    ("copies take each turn", "core.v", "sending & (turn | ~s_any)", "sending"),
    ("mark before alone", "core.v", "y_solo |\n                          y_tape)", "y_solo)"),
    ("whole family dies", "family.v", "(others | lower)", "1'b1"),
    ("nobody dies", "family.v", "(refute[t] & (others | lower))", "(refute[t] & 1'b0)"),
    ("last two both die", "family.v", "(others | lower)", "(|same[t])"),
    ("cut hits strangers", "family.v", "(cut_id != t[3:0]) & same[t][cut_id]", "(cut_id != t[3:0])"),
    ("cut leaves a rival", "family.v", "(cut_id != t[3:0]) & same[t][cut_id]", "(cut_id < t[3:0]) & same[t][cut_id]"),
    ("stop ends everybody", "core.v", "(h_stop ? h_wdata[N-1:0] : {N{1'b0}})", "({N{h_stop}})"),
    ("fork over a live slot", "family.v", "f_sel[t] = ~alive[t] & (cnt[t] < f_n);", "f_sel[t] = (cnt[t] < f_n);"),
    ("fork loses a copy", "family.v", "f_sel[t] = ~alive[t] & (cnt[t] < f_n);", "f_sel[t] = ~alive[t] & (cnt[t] + 5'd1 < f_n);"),
    ("spawn takes an old level", "core.v", "from_spawn ? c_state[8] : c_state[13]", "c_state[13]"),
    ("old instruction meets a new thread", "core.v", "(s_go & ~die[s_tid])", "s_go"),
    ("spawn joins its parent", "core.v", "do_fork ? roots[x_tid*4+:4] : new_root", "roots[x_tid*4+:4]"),
    ("copy misses a register", "thread.v", "4'd7: guard <= wb_data[15:9];", ""),
    ("copy sees an old change again", "thread.v", "seen <= load_seen & ~load_fresh", "seen <= 1'b0 & ~load_fresh"),
    ("copy sends a wrong register", "core.v", "3'd3: d_b = c_p;", "3'd3: d_b = c_q;"),
    ("copy taken from a busy thread", "core.v", "t_run & (is_ev | y_fork | y_spawn", "t_run & (is_ev | y_spawn"),
    ("parent goes on too soon", "core.v", "~(sending & (from_tid == i[3:0]))", "1'b1"),
    ("fork with too few slots", "core.v", "~took & (spare", "(spare"),
    ("fork beside a fork", "core.v", "(~f_ok | busy | h_stop | h_start", "(~f_ok | h_stop | h_start"),
    ("fork beside a stop", "core.v", "(~f_ok | busy | h_stop | h_start", "(~f_ok | busy | h_start"),
    ("fork before a start", "core.v", "h_stop | h_start | f_after)", "h_stop | f_after)"),
    ("held up forks in any order", "core.v", "f_after = lead_v & (lead != x_tid)", "f_after = 1'b0"),
    ("lowest fork always first", "core.v", "f_wait & (16'hfffe << from_tid)", "16'd0"),
    ("held up fork forgotten", "core.v", "(held & ~held_x) | (held_x", "(held & ~held_x) & (held_x"),
    ("handler skipped", "thread.v", "else pc <= h;", "else pc <= pc;"),
    ("pin loses real time", "thread.v", "woke | (act & ~dd & ~cd)", "act & ~dd & ~cd"),
    ("pin before real time", "core.v", "y_pin & ~pin_ok[x_tid]", "y_pin & 1'b0"),
    ("pin beside an older level", "thread.v", "(act & ~dd & ~cd)", "act"),
    ("spawn shares pin changes", "core.v", "c_state[4:3] & {2{~from_spawn}}", "c_state[4:3]"),
    ("flip from a wrong guess", "thread.v", "fell ? wv : dv_n", "dv_n"),
    ("fork sleeps on", "core.v", "f_free >= spare}", "f_free > spare}"),
    ("blocked thread mixes up queues", "thread.v", "wch <= x_ch;", "wch <= 3'd0;"),
    ("pull blocks past a failure", "thread.v", " | (rf & str);", ";"),
    ("late event hidden", "thread.v", "if (run & fire0 & ~gone & is_time & ~m_tape & (|ago)) late <= 1'b1;", ""),
    ("event one clock late", "thread.v", "wire hit = ~ago[16];", "wire hit = ~ago[16] & |ago;"),
    ("timer wraps while idle", "thread.v", "wire far = hit &", "wire far = 1'b0 &"),
    ("copy one clock behind", "core.v", "(|lag)", "(|lag[1:0])"),
    ("open drain drives high", "thread.v", "(m_od & (lvl ^ m_inv_out))", "(m_od & lvl)"),
    ("stuffed bit still due", "thread.v", "st_on & (has_out | has_in) & (rc_n", "st_on & (rc_n"),
    ("word lost as stream ends", "thread.v", "else if (hs == H_OUT) hs <= H_EMPTY;", "else hs <= H_EMPTY;"),
    ("stream takes one word", "thread.v", "+ 5'd1;\n          dr <= word;", "+ 5'd1;\n          dr <= 16'd0;"),
    ("failed rewind moves play", "core.v", "x_back = x_tape & x_insn[0] & t_ok", "x_back = x_tape & x_insn[0]"),
    ("mode clears a stuffed bit", "thread.v", "4'd9) rc <= 3'd0;", "4'd9) {lb, rc} <= 4'd0;"),
    ("mode turns a stuffed bit", "thread.v", "(again ? lb : st_bit)", "(m_same & (lb ^ ~again))"),
    ("edge after its deadline", "thread.v", "& ~bad & ~gone & ~stale;", "& ~bad & ~gone;"),
    ("other wires make an edge", "thread.v", "ck_new = ck_tape & t_other & ~seen;", "ck_new = 1'b0;"),
    ("settings make no edge", "thread.v", "swap <= wb_en &", "swap <= 1'b0 &"),
    ("thread rests after each instruction", "thread.v", "((x_ev & ~x_insn[28]) ? W_PORT", "(~x_insn[28] ? W_PORT"),
    ("thread rests after its burst", "thread.v", "W_PORT:  wake = ~run | rf;", "W_PORT:  wake = (~run & ~ago[0]) | rf;"),
    ("clock lost behind a host's read", "core.v", "& ~c_go & ~h_waits;", "& ~c_go & ~h_waits & (~d_host | d_copy);"),
    ("host waits for a copy to land", "core.v", "wire h_rgo = h_reg & ~c_go;", "wire h_rgo = h_reg & ~c_go & ~busy;"),
    ("tape word never comes back", "core.v", "h_done <= h_mrd | h_trd | m_host;", "h_done <= h_mrd | m_host;"),
    ("empty queue looks full to a host", "core.v", "h_valid <= ~h_pull | s_some[hq];", "h_valid <= 1'b1;"),
]

# faults of one slot which no copy with 4 slots has, so all 14 have to be there
LAST = [
    ("rivals in slot 13 reach pins", "core.v", "act = solo & (~taped", "act = (solo | 16'h2000) & (~taped"),
    ("last copy in slot 13 dies", "family.v", "(others | lower)", "(others | lower | (t == 13))"),
    ("cut spares slot 13", "family.v", "(cut_id != t[3:0]) &", "(cut_id != t[3:0]) & (t != 13) &"),
    ("fork over a live slot 13", "family.v", "f_sel[t] = ~alive[t] &", "f_sel[t] = (~alive[t] | (t == 13)) &"),
    ("stop spares slot 13", "core.v", "h_stop ? h_wdata[N-1:0]", "h_stop ? h_wdata[N-1:0] & 16'hdfff"),
    ("slot 13 never gets a turn", "core.v", "want[i] = elig[i] &", "want[i] = elig[i] & (i != 13) &"),
    ("held up fork of slot 13 forgotten", "core.v", "held <= alive & (", "held <= alive & 16'hdfff & ("),
    ("lone thread in slot 13 not told", "family.v", "solo[t] = ~|same[t]", "solo[t] = ~|same[t] & (t != 13)"),
    ("stranger joins family of slot 13", "family.v", "if (alive[t]) used", "if (alive[t] & (t != 13)) used"),
    ("copy in slot 13 gets no registers", "core.v", "m_copy ? fill[g] :", "m_copy ? fill[g] & (g != 13) :"),
]

# faults of our host port, which has a proof of its own
HOST = [
    ("old tape read answers a next frame", "host.v", "{h_dmem_rd, h_dmem_wr} <= 2'b00;", "h_dmem_wr <= 1'b0;"),
    ("lost tape write goes elsewhere", "host.v", "{h_dmem_rd, h_dmem_wr} <= 2'b00;", "h_dmem_rd <= 1'b0;"),
    ("tape read never gives up", "host.v", "if (cnt == 5'd5) h_dmem_rd <= 1'b0;", ""),
    ("tape read gives up at once", "host.v", "if (cnt == 5'd5) h_dmem_rd <= 1'b0;", "if (cnt == 5'd1) h_dmem_rd <= 1'b0;"),
    ("flag comes a bit late", "host.v", "if (cnt == 5'd6) miso <= good;", "if (cnt == 5'd7) miso <= good;"),
    ("flag shows an old answer", "host.v", "good <= 1'b0;\n              h_dmem_rd", "h_dmem_rd"),
    ("empty queue looks full", "host.v", "good <= h_valid;", "good <= 1'b1;"),
    ("empty queue shows old bits", "host.v", "h_valid ? h_rdata : 16'd0", "h_rdata"),
    ("read word of 15 bits", "host.v", "if (cnt == 5'd23) begin", "if (cnt == 5'd22) begin"),
    ("write word of 15 bits", "host.v", "else if (cnt == 5'd15) begin", "else if (cnt == 5'd14) begin"),
    ("address stays on a write", "host.v", "if (h_imem | h_dmem_wr | h_poly)", "if (h_imem | h_poly)"),
    ("address steps on a queue", "host.v", "if (h_imem | h_dmem_wr | h_poly)", "if (h_imem | h_dmem_wr | h_poly | h_push)"),
    ("address stays on a read", "host.v", "cnt <= 5'd0;\n              h_addr <= h_addr + 10'd1;", "cnt <= 5'd0;"),
    ("address of a frame before", "host.v", "h_addr <= 10'd0;\n            {h", "{h"),
    ("select leaves a count", "host.v", "ph   <= 2'd0;\n        cnt  <= 5'd0;", "ph   <= 2'd0;"),
    ("select leaves a phase", "host.v", "ph   <= 2'd0;\n        cnt  <= 5'd0;", "cnt  <= 5'd0;"),
    ("miso stays up after select", "host.v", "miso <= 1'b0;\n      end else if (up)", "end else if (up)"),
    ("one rise counts twice", "host.v", "up = sck_s[1] & ~sck_s[2]", "up = sck_s[1]"),
    ("request goes out twice", "host.v", "{h_imem, h_dmem_rd, h_dmem_wr, h_push, h_pull, h_start, h_stop, h_reg, h_poly} <= 9'd0;",
     "{h_imem, h_dmem_rd, h_dmem_wr, h_pull, h_start, h_stop, h_reg, h_poly} <= 8'd0;"),
    ("start goes out twice", "host.v", "if (h_took) h_start <= 1'b0;", ""),
    ("irq cleared by any status read", "host.v", "(h_addr[2:0] == 3'd4) & irq", "irq"),
    ("new irq cleared unread", "host.v", "(h_addr[2:0] == 3'd4) & irq", "(h_addr[2:0] == 3'd4)"),
]

# these need more clocks than a search covers, so only induction gets there
DEEP = {"timer wraps while idle", "stuffed bit still due", "held up forks in any order", "lowest fork always first",
        "copy sees an old change again"}

root = pathlib.Path(__file__).parent.parent
OLD = shutil.ignore_patterns("core_prove", "core_small", "core_cover", "core_hunt", "host_prove", "host_faster", "host_cover")


def run(task, file=None, old="", new="", book="core.sby"):
    """one task of core.sby or host.sby on a private copy, with one text replaced"""
    with tempfile.TemporaryDirectory() as tmp:
        for part in ("src", "formal"):
            shutil.copytree(root / part, f"{tmp}/{part}", ignore=OLD)
        if file:
            path = pathlib.Path(tmp, "src", file)
            path.write_text(path.read_text().replace(old, new, 1))
        out = subprocess.run(["sby", "-f", book, task], cwd=f"{tmp}/formal", capture_output=True, text=True).stdout
    seen = {line.split("ssert failed in ")[1] for line in out.splitlines() if "ssert failed in " in line}
    return out, " | ".join(sorted(seen))[:160] or out[-300:]


def hunt(bug):
    """search a copy with one bug in it"""
    name, file, old, new = bug
    if old not in (root / "src" / file).read_text():
        return False, name, f"no longer matches {file}, update this list"
    if bug in LAST:
        out, why = run("small", file, old, new)
        if "DONE (PASS" not in out:
            return False, name, f"4 slots should pass, {why}"
    if bug in HOST:
        out, why = run("prove", file, old, new, "host.sby")
    else:
        out, why = run("prove" if bug in LAST else "small" if name in DEEP else "hunt", file, old, new)
    return "DONE (FAIL" in out or "Temporal induction failed" in out, name, why


def each(pool, bugs):
    """print what happened to each bug, returns how many no proof noticed"""
    missed = 0
    for caught, name, why in pool.map(hunt, bugs):
        missed += not caught
        print(f"{'caught' if caught else 'missed':7} {name:34} {why}", flush=True)
    return missed


part, parts = map(int, (sys.argv[1:] or ["1/1"])[0].split("/"))
with ThreadPoolExecutor(2) as pool:                 # 14 slots need more memory
    missed = each(pool, LAST[part - 1::parts])
with ThreadPoolExecutor(os.cpu_count()) as pool:
    clean = pool.submit(run, "hunt")
    alone = pool.submit(run, "prove", book="host.sby")
    missed += each(pool, (BUGS + HOST)[part - 1::parts])
    results = clean.result(), alone.result()
for out, why in results:
    if "DONE (PASS" not in out:
        sys.exit(f"a proof without a bug did not pass, so rows above prove nothing, {why}")
print("clean     no bug planted")
sys.exit(f"{missed} planted bugs were missed" if missed else 0)
