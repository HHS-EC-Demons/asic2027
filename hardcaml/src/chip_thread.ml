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

module Write_back = struct
  type 'a t =
    { valid : 'a
    ; target : 'a Isa.Register.t
    ; data : 'a [@bits 16]
    ; over : 'a
    ; y_valid : 'a
    ; y : 'a [@bits 16]
    }
  [@@deriving hardcaml]
end

module Queue_event = struct
  type 'a t =
    { pushed : 'a
    ; pulled : 'a
    ; queue : 'a [@bits 3]
    }
  [@@deriving hardcaml]
end

module I = struct
  type 'a t =
    { clocking : 'a Async_clocking.t
    ; pin : 'a [@bits 24]
    ; step : 'a Tape.Step.t
    ; rewind : 'a
    ; act : 'a
    ; load : 'a Load.t
    ; fill_lag : 'a
    ; execute : 'a Execute.t
    ; write_back : 'a Write_back.t
    ; die : 'a
    ; solo : 'a
    ; queue : 'a Queue_event.t
    ; freed : 'a
    }
  [@@deriving hardcaml]
end

module O = struct
  type 'a t =
    { alive : 'a
    ; fill : 'a
    ; root : 'a [@bits 4]
    ; context : 'a Context.t
    ; refute : 'a
    ; ready : 'a
    ; pc : 'a [@bits 9]
    ; run : 'a
    ; port_failed : 'a
    ; hold : 'a
    ; pin_ok : 'a
    ; late : 'a
    ; seen : 'a
    ; data : 'a Wires.Write.t
    ; clock : 'a Wires.Write.t
    }
  [@@deriving hardcaml]
end

let is_edge trigger =
  Util.any_of (Isa.Trigger.Of_signal.is trigger) [ Rise; Fall; Edge ]
;;

let puts (event : _ Isa.Event.t) =
  Util.any_of (Isa.Data_action.Of_signal.is event.data) [ Put; Put_inverse ]
;;
