(** Fields of our instructions as docs/isa.md lists them. Each kind of instruction is a
    record of 32 bits with its lowest field first, so [unpack] decodes a word and [pack]
    makes one. *)

open! Core
open! Hardcaml

module Kind : sig
  module Cases : sig
    type t =
      | Burst
      | Compute
      | Branch
      | System
    [@@deriving sexp_of, compare ~localize, enumerate]
  end

  include Enum.S_enum with module Cases := Cases
end

module Register : sig
  module Cases : sig
    type t =
      | X
      | Y
      | Z
      | P
      | Q
      | Io
      | T
      | H
      | Pins
      | Mode
      | Guard
      | Id
      | Stat
      | Pc
      | Now
      | Zero
    [@@deriving sexp_of, compare ~localize, enumerate]
  end

  include Enum.S_enum with module Cases := Cases
end

module Trigger : sig
  module Cases : sig
    type t =
      | Unset
      | Now
      | P
      | Q
      | Rise
      | Fall
      | Edge
      | High
    [@@deriving sexp_of, compare ~localize, enumerate]
  end

  include Enum.S_enum with module Cases := Cases
end

module Data_action : sig
  module Cases : sig
    type t =
      | Nothing
      | Put
      | Put_inverse
      | Low
      | High
      | Release
      | Copy
      | Flip
    [@@deriving sexp_of, compare ~localize, enumerate]
  end

  include Enum.S_enum with module Cases := Cases
end

module Clock_action : sig
  module Cases : sig
    type t =
      | Nothing
      | Low
      | High
      | Release
    [@@deriving sexp_of, compare ~localize, enumerate]
  end

  include Enum.S_enum with module Cases := Cases
end

module Claim : sig
  module Cases : sig
    type t =
      | Nothing
      | Is_low
      | Is_high
      | Is_out
      | Is_match
      | Is_same
      | Is_flip
      | Is_pair
    [@@deriving sexp_of, compare ~localize, enumerate]
  end

  include Enum.S_enum with module Cases := Cases
end

module Alu_op : sig
  module Cases : sig
    type t =
      | Move
      | Add
      | Sub
      | And
      | Or
      | Xor
      | Shift_left
      | Shift_right
      | Reverse
      | Parity
      | Crc
      | Load
      | Store
    [@@deriving sexp_of, compare ~localize, enumerate]
  end

  include Enum.S_enum with module Cases := Cases
end

module Condition : sig
  module Cases : sig
    type t =
      | Equal
      | Not_equal
      | Below
      | Not_below
      | Bit_set
      | Bit_clear
      | Dec
      | Always
    [@@deriving sexp_of, compare ~localize, enumerate]
  end

  include Enum.S_enum with module Cases := Cases
end

module System_op : sig
  module Cases : sig
    type t =
      | Halt
      | Fork
      | Cut
      | Solo
      | Push
      | Pull
      | Pin
      | Spawn
      | Jump_register
      | Jump_and_link
      | Irq
      | Idle
      | Sync
      | Tape
    [@@deriving sexp_of, compare ~localize, enumerate]
  end

  include Enum.S_enum with module Cases := Cases
end

(** One of two events a burst repeats, which waits for its trigger and then acts. *)
module Event : sig
  type 'a t =
    { claim : 'a Claim.t
    ; clock : 'a Clock_action.t
    ; data : 'a Data_action.t
    ; get : 'a
    ; trigger : 'a Trigger.t
    }
  [@@deriving hardcaml]
end

module Burst : sig
  type 'a t =
    { second : 'a Event.t
    ; first : 'a Event.t
    ; rounds : 'a (** minus 1 *)
    ; stream : 'a
    ; at_once : 'a (** first event has no wait *)
    ; kind : 'a Kind.t
    }
  [@@deriving hardcaml]
end

module Compute : sig
  type 'a t =
    { number : 'a (** or a second source in its low 3 bits *)
    ; adds_z : 'a
    ; source : 'a Register.t
    ; target : 'a Register.t
    ; immediate : 'a (** second source is [number] *)
    ; op : 'a Alu_op.t
    ; kind : 'a Kind.t
    }
  [@@deriving hardcaml]
end

(** A claim is a branch which ends its thread instead of a jump. *)
module Branch : sig
  type 'a t =
    { address : 'a
    ; number_low : 'a
    ; source : 'a Register.t
    ; number_high : 'a
    ; condition : 'a Condition.t
    ; claim : 'a
    ; kind : 'a Kind.t
    }
  [@@deriving hardcaml]
end

module System : sig
  type 'a t =
    { address : 'a (** or a count, a queue, or a pin with its code *)
    ; unused_low : 'a
    ; source : 'a Register.t
    ; target : 'a Register.t
    ; unused_high : 'a
    ; op : 'a System_op.t
    ; kind : 'a Kind.t
    }
  [@@deriving hardcaml]
end
