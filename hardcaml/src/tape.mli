(** Records four wires and shows them to listeners, live or from an earlier moment.

    Time stands still while a listener is busy, then runs faster until it is live again.
    Each change takes one word, which holds 4 new levels and how long old levels lasted. *)

open! Core
open! Hardcaml

(** Time passing for listeners. *)
module Step : sig
  type 'a t =
    { clocks : 'a (** passing on this clock *)
    ; moves : 'a (** a step on this clock, maybe of no time *)
    ; before : 'a (** levels just before a last step ended *)
    ; wide : 'a (** which took more than one clock *)
    ; other : 'a (** or got to other wires, which is no edge *)
    }
  [@@deriving hardcaml]
end

(** A host reads or writes a word, and holds its request until an ack. *)
module Access : sig
  type 'a t =
    { request : 'a
    ; write : 'a
    ; address : 'a
    ; data : 'a
    }
  [@@deriving hardcaml]
end

module I : sig
  type 'a t =
    { clocking : 'a Async_clocking.t
    ; pin : 'a (** settled levels of wires 0 to 19 *)
    ; mark : 'a (** remember this moment *)
    ; heard : 'a (** as listeners see it, not in real time *)
    ; group : 'a (** which four wires to record from now on *)
    ; back : 'a (** play again from there *)
    ; speed : 'a (** log2 of clocks passed per clock while behind *)
    ; hold : 'a (** a listener is still busy, so time stands still *)
    ; looked : 'a (** a burst of whoever marks has seen this moment *)
    ; host : 'a Access.t
    }
  [@@deriving hardcaml]
end

module O : sig
  type 'a t =
    { now : 'a (** time as listeners see it *)
    ; levels : 'a (** after a last step *)
    ; step : 'a Step.t
    ; live : 'a
    ; marked : 'a (** a marked moment is still on tape *)
    ; lost : 'a (** a listener fell 511 changes behind *)
    ; head : 'a (** next word to record *)
    ; ack : 'a
    ; q : 'a
    }
  [@@deriving hardcaml]
end

val hierarchical
  :  build_mode:Build_mode.t
  -> Scope.t
  -> Interface.Create_fn(I)(O).t
