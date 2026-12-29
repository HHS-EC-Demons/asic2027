open! Core
open! Hardcaml

type 'a t =
  { clk : 'a
  ; rst_n : 'a
  }
[@@deriving hardcaml]

let to_spec { clk; rst_n } =
  Signal.Reg_spec.create () ~clock:clk ~reset:rst_n ~reset_level:Low
;;
