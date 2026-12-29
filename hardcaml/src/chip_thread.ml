open! Core
open! Hardcaml
open! Signal

module Block = struct
  module Cases = struct
    type t =
      | Nothing
      | Port
      | Word
      | Unsent
      | Alone
      | Queue_empty
      | Queue_full
      | Slot
    [@@deriving sexp_of, compare ~localize, enumerate]
  end

  include Enum.Make_binary (Cases)
end

module Line = struct
  type 'a t =
    { equal_bits : 'a [@bits 3]
    ; clock_pending : 'a
    ; data_pending : 'a
    ; clock_drive : 'a
    ; clock_level : 'a
    ; data_drive : 'a
    ; data_level : 'a
    ; last_bit : 'a
    ; last_get : 'a
    ; io_state : 'a Isa.Io_state.t
    ; data_sent : 'a
    }
  [@@deriving hardcaml]
end

module Context = struct
  type 'a t =
    { x : 'a [@bits 16]
    ; y : 'a [@bits 16]
    ; z : 'a [@bits 16]
    ; p : 'a [@bits 16]
    ; q : 'a [@bits 16]
    ; io : 'a [@bits 16]
    ; h : 'a [@bits 9]
    ; pins : 'a [@bits 15]
    ; mode : 'a [@bits 14]
    ; guard : 'a [@bits 7]
    ; since : 'a [@bits 17]
    ; line : 'a Line.t
    }
  [@@deriving hardcaml]
end

module Load = struct
  type 'a t =
    { valid : 'a
    ; fresh : 'a
    ; number : 'a [@bits 4]
    ; root : 'a [@bits 4]
    ; pc : 'a [@bits 9]
    ; tape : 'a
    ; seen : 'a
    }
  [@@deriving hardcaml]
end

module Execute = struct
  type 'a t =
    { valid : 'a
    ; blocks : 'a
    ; reason : 'a Block.t
    ; detail : 'a [@bits 3]
    ; next_pc : 'a [@bits 9]
    ; to_handler : 'a
    ; starts : 'a
    ; burst : 'a Isa.Burst.t
    ; takes_io : 'a
    ; idle : 'a
    ; halt : 'a
    ; claim_fails : 'a
    }
  [@@deriving hardcaml]
end
