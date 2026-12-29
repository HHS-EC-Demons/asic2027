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

module Event = struct
  type 'a t =
    { claim : 'a Claim.t
    ; clock : 'a Clock_action.t
    ; data : 'a Data_action.t
    ; get : 'a
    ; trigger : 'a Trigger.t
    }
  [@@deriving hardcaml]
end

module Burst = struct
  type 'a t =
    { second : 'a Event.t
    ; first : 'a Event.t
    ; rounds : 'a [@bits 4]
    ; stream : 'a
    ; at_once : 'a
    ; kind : 'a Kind.t
    }
  [@@deriving hardcaml]
end

module Compute = struct
  type 'a t =
    { number : 'a [@bits 16]
    ; adds_z : 'a
    ; source : 'a Register.t
    ; target : 'a Register.t
    ; immediate : 'a
    ; op : 'a Alu_op.t
    ; kind : 'a Kind.t
    }
  [@@deriving hardcaml]
end

module Branch = struct
  type 'a t =
    { address : 'a [@bits 9]
    ; number_low : 'a [@bits 8]
    ; source : 'a Register.t
    ; number_high : 'a [@bits 5]
    ; condition : 'a Condition.t
    ; claim : 'a
    ; kind : 'a Kind.t
    }
  [@@deriving hardcaml]
end

module System = struct
  type 'a t =
    { address : 'a [@bits 9]
    ; unused_low : 'a [@bits 8]
    ; source : 'a Register.t
    ; target : 'a Register.t
    ; unused_high : 'a
    ; op : 'a System_op.t
    ; kind : 'a Kind.t
    }
  [@@deriving hardcaml]
end

module Io_state = struct
  module Cases = struct
    type t =
      | Empty
      | Out
      | In
    [@@deriving sexp_of, compare ~localize, enumerate]
  end

  include Enum.Make_binary (Cases)
end

module Pins = struct
  type 'a t =
    { data_in : 'a [@bits 5]
    ; clock : 'a [@bits 5]
    ; data_out : 'a [@bits 5]
    }
  [@@deriving hardcaml]
end

module Mode = struct
  type 'a t =
    { inv_in : 'a
    ; inv_ck : 'a
    ; inv_out : 'a
    ; lsb : 'a
    ; nrzi : 'a
    ; diff : 'a
    ; od : 'a
    ; sync : 'a
    ; limit : 'a
    ; stuff : 'a [@bits 3]
    ; same : 'a
    ; tape : 'a
    }
  [@@deriving hardcaml]
end

module Guard = struct
  type 'a t =
    { wire : 'a [@bits 5]
    ; level : 'a
    ; on : 'a
    }
  [@@deriving hardcaml]
end
