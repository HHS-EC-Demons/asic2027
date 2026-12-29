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
