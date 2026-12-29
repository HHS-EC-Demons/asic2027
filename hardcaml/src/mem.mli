(** Memories with 512 words and one port. A word read arrives one clock later and stays
    until a next read. For [Synthesis] each is a macro of our foundry, which is a black
    box here, and for [Simulation] each is an array. *)

open! Core
open! Hardcaml

module Port : sig
  type 'a t =
    { clk : 'a
    ; enable : 'a
    ; write : 'a (** reads while low *)
    ; address : 'a
    ; data : 'a
    }
  [@@deriving hardcaml]
end

(** Instructions of 32 bits, written one half at a time. *)
module Imem : sig
  module I : sig
    type 'a t =
      { port : 'a Port.t
      ; high : 'a (** half to write *)
      }
    [@@deriving hardcaml]
  end

  module O : sig
    type 'a t = { q : 'a } [@@deriving hardcaml]
  end

  val hierarchical
    :  build_mode:Build_mode.t
    -> Scope.t
    -> Interface.Create_fn(I)(O).t
end

(** Data words of 16 bits. *)
module Dmem : sig
  module I = Port

  module O : sig
    type 'a t = { q : 'a } [@@deriving hardcaml]
  end

  val hierarchical
    :  build_mode:Build_mode.t
    -> ?instance:string
    -> Scope.t
    -> Interface.Create_fn(I)(O).t
end
