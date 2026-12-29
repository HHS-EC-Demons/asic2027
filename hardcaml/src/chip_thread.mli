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
