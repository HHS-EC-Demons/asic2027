# Our chip in Hardcaml

`hardcaml/` holds our chip a second time, written in [Hardcaml](https://github.com/janestreet/hardcaml) with one OCaml file for each Verilog module and a number of thread slots you can set. `formal/twin.py` proves this copy equal to our Verilog and to finished gates of our layout, for any input and from any state.

Instructions, wire settings and line state are records, so one `unpack` decodes a word. Each memory is a macro of our foundry in generated Verilog and an array in OCaml tests.

## Build

These commands need [opam](https://opam.ocaml.org/doc/Install.html) 2.6, on Ubuntu also `autoconf`, `libgmp-dev` and `zlib1g-dev`, and for a proof yosys from [OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build). An install also builds a compiler and took 41 minutes on a GitHub runner.

```
opam switch create . --no-install --packages=ocaml-variants.5.4.0+ox --repos=ox=git+https://github.com/oxcaml/opam-repository.git#5ff118a6d20fc726ca45ec51f8b2d72428c096dd,default
opam install ./hardcaml --deps-only
opam exec -- dune test --root hardcaml                                            # build and test
opam exec -- dune exec --root hardcaml bin/generate.exe -- -slots 14 > twin.v     # write Verilog
python3 formal/twin.py src twin.v                                                 # prove
```

## Proofs

Registers of both sides pair up by name, through a short table where names differ. For each next level of a register, each output and each pin of a memory, `yosys-abc` then proves no input and no state gives two answers. [Run 52609995939](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52609995939) printed these results, and equal lines with 3827, 5867 and 9947 results for 4, 8 and 16 slots.

| Our Hardcaml against | Result |
|---|---|
| our Verilog | PROVED all 8927 results equal, for any input and from any state, with 14 slots |
| finished gates of [run 52412428710](https://github.com/HHS-EC-Demons/asic2027/actions/runs/52412428710) | PROVED all 8923 results equal, for any input and from any state |
| our Verilog, with 100 faults planted one at a time | CAUGHT 98 of 100 planted faults, 2 change no result and 0 show only for a slot number past our last slot |

A planted fault changes one operator or one constant of generated Verilog, in each module in turn. Both faults without a failed proof sit in a decoder, on lines for family numbers which 4 slots never use, and a second proof shows no result changes.

## What this does not show

Both copies may share a mistake, since our Hardcaml follows our Verilog, and no proof of equality finds one. Delays are not part of a proof, `test/test_delays.py` checks these. Words inside a memory count as equal, because both sides have one macro there. States with a slot number past our last slot are left out, and a second proof shows none ever comes up. Other pins of a memory which is off may differ.

## A guess which ends

Copy 0 guesses a high `ui0`. Copy 1 guesses a low one and has an answer ready early, a low `uo0`, but no pin moves while both are alive. Once `ui0` falls, copy 0 is gone 3 clocks later, and this answer reaches `uo0` one clock after. `hardcaml/test/test_chip.ml` prints this waveform.

```
┌Signals────────┐┌Waves───────────────────────────────────────────────────────┐
│clock          ││──┐ ┌─┐ ┌─┐ ┌─┐ ┌─┐ ┌─┐ ┌─┐ ┌─┐ ┌─┐ ┌─┐ ┌─┐ ┌─┐ ┌─┐ ┌─┐ ┌─┐ │
│               ││  └─┘ └─┘ └─┘ └─┘ └─┘ └─┘ └─┘ └─┘ └─┘ └─┘ └─┘ └─┘ └─┘ └─┘ └─│
│ui0            ││────────────────────────────┐                               │
│               ││                            └───────────────────────────────│
│copy 0 is alive││────────────────────────────────────────┐                   │
│               ││                                        └───────────────────│
│copy 1 is alive││────────────────────────────────────────────────────────────│
│               ││                                                            │
│answer is ready││            ┌───────────────────────────────┐               │
│               ││────────────┘                               └───────────────│
│uo0            ││────────────────────────────────────────────┐               │
│               ││                                            └───────────────│
└───────────────┘└────────────────────────────────────────────────────────────┘
```
