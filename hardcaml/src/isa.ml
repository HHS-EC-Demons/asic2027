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
