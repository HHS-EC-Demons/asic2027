(** A clock and a reset which is low while active and needs no clock. *)

open! Core
open! Hardcaml

type 'a t =
  { clk : 'a
  ; rst_n : 'a
  }
[@@deriving hardcaml]

val to_spec : Signal.t t -> Signal.Reg_spec.t
