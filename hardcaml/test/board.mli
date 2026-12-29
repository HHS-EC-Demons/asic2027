(** Our chip with four thread slots, and only pads our tests use. *)

open! Core
open! Hardcaml

module I : sig
  type 'a t =
    { clocking : 'a Asic2027.Async_clocking.t
    ; sck : 'a
    ; mosi : 'a
    ; cs_n : 'a
    ; ui0 : 'a
    }
  [@@deriving hardcaml]
end

module O : sig
  type 'a t = { uo0 : 'a } [@@deriving hardcaml]
end

type sim := (Bits.t ref I.t, Bits.t ref O.t) Cyclesim.t

(** Writes [program] over our host port, starts a thread on its first word and calls a
    test. Then prints a waveform of [signals], pairs of a name inside our chip and a plain
    name, which starts 3 clocks before [from] first has a level. *)
val run
  :  program:string list
  -> signals:(string * string) list
  -> from:string * Bits.t
  -> clocks:int
  -> ?clocks_per_character:int
  -> (sim -> unit)
  -> unit

(** Puts a word from our host into a queue. *)
val push : sim -> queue:int -> int -> unit

(** Runs until a register of one bit, by its name inside our chip, is high. *)
val wait_for : sim -> string -> unit
