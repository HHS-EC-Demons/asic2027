open! Core
open! Hardcaml

(* [fork 2] turns one thread into two copies, with [x] 0 in copy 0 and 1 in copy 1. Soon
   both claim an [x] of 1, so copy 0 is gone one clock later. *)
let%expect_test "a copy with a false claim is gone one clock later" =
  Board.run
    ~program:
      [ "c5fe0002" (* fork 2 *)
      ; "427e0002" (* mov p, 2 *)
      ; "20200400" (* do 1 { now: ; p: } *)
      ; "a0000200" (* claim x == 1 *)
      ; "9c1e0004" (* stay: jmp stay *)
      ]
    ~signals:
      [ "clk", "clock"
      ; "core$slot_0$o$alive", "copy 0 is alive"
      ; "core$slot_1$o$alive", "copy 1 is alive"
      ; "core$slot_0$o$refute", "claim of copy 0 is false"
      ]
    ~from:("core$slot_1$o$alive", Bits.vdd)
    ~clocks:15
    (Cyclesim.cycle ~n:60);
  [%expect
    {|
    ┌Signals─────────────────┐┌Waves───────────────────────────────────────────────────────┐
    │clock                   ││──┐ ┌─┐ ┌─┐ ┌─┐ ┌─┐ ┌─┐ ┌─┐ ┌─┐ ┌─┐ ┌─┐ ┌─┐ ┌─┐ ┌─┐ ┌─┐ ┌─┐ │
    │                        ││  └─┘ └─┘ └─┘ └─┘ └─┘ └─┘ └─┘ └─┘ └─┘ └─┘ └─┘ └─┘ └─┘ └─┘ └─│
    │copy 0 is alive         ││────────────────────────────────────────────────────────┐   │
    │                        ││                                                        └───│
    │copy 1 is alive         ││            ┌───────────────────────────────────────────────│
    │                        ││────────────┘                                               │
    │claim of copy 0 is false││                                                    ┌───┐   │
    │                        ││────────────────────────────────────────────────────┘   └───│
    └────────────────────────┘└────────────────────────────────────────────────────────────┘
    |}]
;;

(* Copy 0 is a guess of a high [ui0]. Copy 1 is a guess of a low one and has its answer
   ready early, a low [uo0], but no pin moves while both are alive. Then [ui0] falls, so
   copy 0 is gone and [uo0] falls as well. *)
let%expect_test "a copy with rivals moves no pin until it is alone" =
  let answer = "core$slot_1$context$line$data_pending" in
  Board.run
    ~program:
      [ "431e23ff" (* wire out=uo0 *)
      ; "c5fe0002" (* fork 2 *)
      ; "80000206" (* beq x, 1, early *)
      ; "435e0048" (* guard ui0 low *)
      ; "00900000" (* do 1 { rise: get } *)
      ; "9c1e0005" (* stay: jmp stay *)
      ; "20260000" (* early: do 1 { now: d0 } *)
      ; "9c1e0005" (* jmp stay *)
      ]
    ~signals:
      [ "clk", "clock"
      ; "ui0", "ui0"
      ; "core$slot_0$o$alive", "copy 0 is alive"
      ; "core$slot_1$o$alive", "copy 1 is alive"
      ; answer, "answer is ready"
      ; "uo0", "uo0"
      ]
    ~from:(answer, Bits.vdd)
    ~clocks:15
    (fun sim ->
      Board.wait_for sim answer;
      Cyclesim.cycle sim ~n:4;
      (Cyclesim.inputs sim).ui0 := Bits.gnd;
      Cyclesim.cycle sim ~n:20);
  [%expect
    {|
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
    |}]
;;

(* [programs/uart_tx.s] sends bytes from queue 0 at 115200 baud, so a bit takes 521
   clocks, about 4 characters below. A start bit is low, 8 bits of data go low bit first,
   and stop bits are high. *)
let%expect_test "a program sends a byte" =
  let clocks_per_bit = 521 in
  Board.run
    ~program:(In_channel.read_lines "uart_tx.hex")
    ~signals:[ "uo0", "uo0" ]
    ~from:("uo0", Bits.gnd)
    ~clocks:(12 * clocks_per_bit)
    ~clocks_per_character:130
    (fun sim ->
      let uo0 () = !((Cyclesim.outputs sim).uo0) in
      Board.push sim ~queue:0 (Char.to_int 'J');
      while Bits.to_bool (uo0 ()) do
        Cyclesim.cycle sim
      done;
      (* to half way into each bit *)
      Cyclesim.cycle sim ~n:(clocks_per_bit / 2);
      let byte = ref (Bits.zero 8) in
      for _ = 1 to 8 do
        Cyclesim.cycle sim ~n:clocks_per_bit;
        byte := Bits.(uo0 () @: msbs !byte)
      done;
      Cyclesim.cycle sim ~n:(4 * clocks_per_bit);
      print_s [%message "uo0 sent" ~_:(Bits.to_char !byte : char)]);
  [%expect
    {|
    ("uo0 sent" J)
    ┌Sig┐┌Waves───────────────────────────────────────────┐
    │uo0││┐       ┌───┐   ┌───┐       ┌───┐   ┌───────────│
    │   ││└───────┘   └───┘   └───────┘   └───┘           │
    └───┘└────────────────────────────────────────────────┘
    |}]
;;
