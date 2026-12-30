(** Sums, logic, shifts, parity and a CRC, all in one clock. *)

open! Core
open! Hardcaml

module I : sig
  type 'a t =
    { fn : 'a Isa.Alu_op.t
    ; a : 'a
    ; b : 'a
    ; cx : 'a (** low half of a running CRC *)
    ; cy : 'a (** and its high half *)
    ; poly : 'a
    }
  [@@deriving hardcaml]
end

module O : sig
  type 'a t =
    { r : 'a
    ; ry : 'a (** high half of a CRC *)
    }
  [@@deriving hardcaml]
end

val hierarchical : Scope.t -> Interface.Create_fn(I)(O).t
