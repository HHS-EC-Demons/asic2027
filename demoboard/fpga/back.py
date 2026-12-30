# SPDX-License-Identifier: Apache-2.0
"""gives a circuit read back from an iCE40 design file our chip's ports, back.py <from icebox_vlog> <cells> <out>"""

import re
import sys

PORTS = [f"ui_in[{i}]" for i in range(8)] + [f"uo_out[{i}]" for i in range(8)] + ["clk", "rst_n"]
WIRES = [f"uio[{i}]" for i in range(8)]


def names_left(kind, names, known, found):
    """a list of wires or registers without our ports, since icebox_vlog lists these here too"""
    left = []
    for name in names.split(", "):
        bare = name.removesuffix(" = 0").strip()
        (found if bare in known else left).append(bare if bare in known else name)
    return f"{kind} {', '.join(left)};" if left else ""


def main(back, cells, out):
    with open(back) as f:
        text = f.read()
    names = [f"\\{port} " if "[" in port else port for port in PORTS]
    for i, wire in enumerate(WIRES):            # an output with an enable becomes two outputs
        name = f"\\{wire} "
        text, n = re.subn(rf"assign {re.escape(name)} *= (.*) \? (.*) : 1'bz;",
                          lambda m: f"assign \\out[{i}] = {m[2]};\nassign \\oe[{i}] = {m[1]};", text)
        assert n == 1, f"{wire} has {n} drivers"
        three = rf"input \\uio[{i}] , output \\out[{i}] , output \\oe[{i}] "
        text, n = re.subn(rf"inout {re.escape(name)}", three, text)
        assert n == 1, f"{wire} is {n} times a port"
    known = {name.strip() for name in names} | {f"\\{wire}" for wire in WIRES}
    text = re.sub("^wire (.*);$", lambda m: names_left("wire", m[1], known, []), text, flags=re.M)
    kept = []                                   # outputs which come straight from a flip-flop
    text = re.sub("^reg (.*);$", lambda m: names_left("reg", m[1], known, kept), text, flags=re.M)
    for name in kept:
        text, n = re.subn(rf"output {re.escape(name)} ", lambda m: f"output reg {name} ", text)
        assert n == 1, f"{name} is {n} times an output"
    start = "".join(f"initial {name} = 0;\n" for name in kept)
    text = re.sub(r"^module tt_fpga_top .*;\n", lambda m: m[0] + start, text, flags=re.M)
    ports = [f".{name}({port})" for name, port in zip(names, PORTS)]
    ports += [f".\\{name}[{i}] ({ours}[{i}])" for i in range(8)
              for name, ours in (("uio", "uio_in"), ("out", "uio_out"), ("oe", "uio_oe"))]
    with open(cells) as f:                      # one memory cell, as yosys models it
        ram = re.search(r"^module SB_RAM40_4K\b.*?^endmodule", f.read(), re.S | re.M)[0]
    ram = re.sub(r"^\s*specify\b.*?^\s*endspecify", "", ram, flags=re.S | re.M)
    ram = re.sub(r" `ICE40_DEFAULT_ASSIGNMENT_(0|1|V\(.*?\))", "", ram)        # icebox_vlog joins each pin
    join = ",\n      "
    with open(out, "w") as f:
        f.write(f"""`timescale 1ns / 1ps
{ram}

{text}
module tt_um_hhs_asic2027 (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);
  tt_fpga_top chip (
      {join.join(ports)}
  );
endmodule
""")
    flops = len(re.findall("^/[*] FF .* always", text, re.M))
    print(f"BACK {text.count('/* LUT ')} tables, {flops} flip-flops and {text.count('SB_RAM40_4K')} memories")


main(*sys.argv[1:])
