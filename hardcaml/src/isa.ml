open! Core
open! Hardcaml

module Kind = struct
  module Cases = struct
    type t =
      | Burst
      | Compute
      | Branch
      | System
    [@@deriving sexp_of, compare ~localize, enumerate]
  end

  include Enum.Make_binary (Cases)
end

module Register = struct
  module Cases = struct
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

  include Enum.Make_binary (Cases)
end

module Trigger = struct
  module Cases = struct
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

  include Enum.Make_binary (Cases)
end

module Data_action = struct
  module Cases = struct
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

  include Enum.Make_binary (Cases)
end

module Clock_action = struct
  module Cases = struct
    type t =
      | Nothing
      | Low
      | High
      | Release
    [@@deriving sexp_of, compare ~localize, enumerate]
  end

  include Enum.Make_binary (Cases)
end

module Claim = struct
  module Cases = struct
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

  include Enum.Make_binary (Cases)
end

module Alu_op = struct
  module Cases = struct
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

  include Enum.Make_binary (Cases)
end

module Condition = struct
  module Cases = struct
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

  include Enum.Make_binary (Cases)
end

module System_op = struct
  module Cases = struct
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

  include Enum.Make_binary (Cases)
end
