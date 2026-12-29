(** One thread slot, with its registers and a port which touches wires on exact clocks. *)

open! Core
open! Hardcaml

(** Reasons for a thread to stand still. *)
module Block : sig
  module Cases : sig
    type t =
      | Nothing
      | Port (** a burst still runs *)
      | Word (** none in [io] *)
      | Unsent (** [io] still holds one *)
      | Alone (** rivals are left, or play is not live *)
      | Queue_empty
      | Queue_full
      | Slot (** too few are free *)
    [@@deriving sexp_of, compare ~localize, enumerate]
  end

  include Enum.S_enum with module Cases := Cases
end

(** Line state, 14 bits which travel to a copy as one word. *)
module Line : sig
  type 'a t =
    { equal_bits : 'a (** in a row, for bit stuffing *)
    ; clock_pending : 'a (** a change no pad has seen yet *)
    ; data_pending : 'a
    ; clock_drive : 'a
    ; clock_level : 'a
    ; data_drive : 'a
    ; data_level : 'a
    ; last_bit : 'a
    ; last_get : 'a
    ; io_state : 'a Isa.Io_state.t
    ; data_sent : 'a (** level a pad got last, while [data_level] may still be pending *)
    }
  [@@deriving hardcaml]
end

(** Registers a copy inherits. *)
module Context : sig
  type 'a t =
    { x : 'a
    ; y : 'a
    ; z : 'a
    ; p : 'a
    ; q : 'a
    ; io : 'a
    ; h : 'a
    ; pins : 'a (** as {!Isa.Pins} *)
    ; mode : 'a (** as {!Isa.Mode} *)
    ; guard : 'a (** as {!Isa.Guard} *)
    ; since : 'a (** clocks since last event, below 0 until a next one is due *)
    ; line : 'a Line.t
    }
  [@@deriving hardcaml]
end

(** What a new thread starts with. *)
module Load : sig
  type 'a t =
    { valid : 'a
    ; fresh : 'a (** start clean, and not as a copy *)
    ; number : 'a (** of this copy, for its [x] *)
    ; root : 'a
    ; pc : 'a
    ; tape : 'a (** a parent counts tape time *)
    ; seen : 'a (** and has looked at tape since its last step *)
    }
  [@@deriving hardcaml]
end

(** What an instruction in our execute stage does to its thread. *)
module Execute : sig
  type 'a t =
    { valid : 'a
    ; blocks : 'a (** keep [pc] and try again later *)
    ; reason : 'a Block.t
    ; detail : 'a (** which queue, or for [Alone] whether this waits for live play *)
    ; next_pc : 'a
    ; to_handler : 'a (** a port failed before, and this instruction tells *)
    ; starts : 'a (** a burst *)
    ; burst : 'a Isa.Burst.t
    ; takes_io : 'a
    ; idle : 'a
    ; halt : 'a
    ; claim_fails : 'a
    }
  [@@deriving hardcaml]
end

module Write_back : sig
  type 'a t =
    { valid : 'a
    ; target : 'a Isa.Register.t
    ; data : 'a
    ; over : 'a (** a word nobody read, which a program may do on purpose *)
    ; y_valid : 'a
    ; y : 'a
    }
  [@@deriving hardcaml]
end

(** Last change of a queue. *)
module Queue_event : sig
  type 'a t =
    { pushed : 'a
    ; pulled : 'a
    ; queue : 'a
    }
  [@@deriving hardcaml]
end

module I : sig
  type 'a t =
    { clocking : 'a Async_clocking.t
    ; pin : 'a (** settled levels of all 24 wires *)
    ; step : 'a Tape.Step.t
    ; rewind : 'a (** play goes back to a marked moment *)
    ; act : 'a (** may touch real wires *)
    ; load : 'a Load.t
    ; fill_lag : 'a (** add a clock which passed while a copy was on its way *)
    ; execute : 'a Execute.t
    ; write_back : 'a Write_back.t
    ; die : 'a
    ; solo : 'a
    ; queue : 'a Queue_event.t
    ; freed : 'a (** more slots are free now *)
    }
  [@@deriving hardcaml]
end

module O : sig
  type 'a t =
    { alive : 'a
    ; fill : 'a (** registers of a copy still arrive, two at a time *)
    ; root : 'a
    ; context : 'a Context.t
    ; refute : 'a (** a claim is false *)
    ; ready : 'a (** to issue an instruction *)
    ; pc : 'a
    ; run : 'a (** a burst runs *)
    ; port_failed : 'a
    ; hold : 'a (** busy between bursts, so tape must stop *)
    ; pin_ok : 'a (** a [pin] instruction may run *)
    ; late : 'a
    ; seen : 'a (** a burst has looked at tape since its last step *)
    ; data : 'a Wires.Write.t
    ; clock : 'a Wires.Write.t
    }
  [@@deriving hardcaml]
end

(** [id] is a root this slot has after reset. *)
val hierarchical : id:int -> Scope.t -> Interface.Create_fn(I)(O).t
