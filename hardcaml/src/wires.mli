(** Registers which drive our wires. Wires 0 to 7 are uio, 8 to 13 are uo, and 16 to 19
    stay on chip. *)

open! Core
open! Hardcaml

module Write : sig
  type 'a t =
    { valid : 'a
    ; level : 'a
    ; drive : 'a (** low releases this wire *)
    ; index : 'a
    }
  [@@deriving hardcaml]
end

module Make (_ : Config.S) : sig
  module I : sig
    type 'a t =
      { clocking : 'a Async_clocking.t
      ; data : 'a Write.t list (** from a port of each slot *)
      ; clock : 'a Write.t list (** likewise *)
      ; pin : 'a Write.t (** from an instruction *)
      }
    [@@deriving hardcaml]
  end

  module O : sig
    type 'a t =
      { level : 'a
      ; drive : 'a
      }
    [@@deriving hardcaml]
  end

  val hierarchical : Scope.t -> Interface.Create_fn(I)(O).t
end
