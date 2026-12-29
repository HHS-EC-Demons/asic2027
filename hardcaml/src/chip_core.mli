(** One shared pipeline for all threads, with one instruction in flight for each thread. It
    picks a ready thread, reads its registers in stage [d], executes in stage [x] and
    writes back in stage [m]. *)

open! Core
open! Hardcaml

module Make (_ : Config.S) : sig
  module I : sig
    type 'a t =
      { clocking : 'a Async_clocking.t
      ; pad_in : 'a (** settled levels, uio low and ui high *)
      ; request : 'a Host.Request.t
      }
    [@@deriving hardcaml]
  end

  module O : sig
    type 'a t =
      { level : 'a (** of all 24 wires *)
      ; drive : 'a
      ; answer : 'a Host.Answer.t
      ; status : 'a Host.Status.t
      }
    [@@deriving hardcaml]
  end

  val hierarchical
    :  build_mode:Build_mode.t
    -> Scope.t
    -> Interface.Create_fn(I)(O).t
end
