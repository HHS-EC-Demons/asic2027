(** Threads with one root are rival copies of one program. Family logic looks at all of
    their failed claims at once and picks who goes. It also finds free slots for new
    copies. *)

open! Core
open! Hardcaml

module Make (_ : Config.S) : sig
  module I : sig
    type 'a t =
      { alive : 'a (** one bit for each slot, as below *)
      ; roots : 'a list
      ; refute : 'a (** a claim of this thread is false *)
      ; cut : 'a (** all rivals of [cut_id] go *)
      ; cut_id : 'a
      ; stop : 'a (** a host ends this thread *)
      ; copies : 'a (** of a next fork, with its parent *)
      }
    [@@deriving hardcaml]
  end

  module O : sig
    type 'a t =
      { die : 'a
      ; solo : 'a (** no rival is left *)
      ; new_root : 'a (** a root nobody uses *)
      ; free : 'a (** number of free slots *)
      ; chosen : 'a (** free slots a fork takes *)
      ; number : 'a list (** of a copy in this slot, from 1 *)
      }
    [@@deriving hardcaml]
  end

  val hierarchical : Scope.t -> Interface.Create_fn(I)(O).t
end
