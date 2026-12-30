(** An SPI target for a host computer, in mode 0, high bit first, at up to one eighth of
    our clock. *)

open! Core
open! Hardcaml

(** A pulse for each kind of request stays high until an ack. *)
module Request : sig
  type 'a t =
    { imem : 'a (** write half an instruction *)
    ; read : 'a (** a data word or a word of tape *)
    ; write : 'a
    ; push : 'a
    ; pull : 'a
    ; start : 'a (** a thread *)
    ; stop : 'a (** a thread for each bit of [data] *)
    ; register : 'a (** read one *)
    ; poly : 'a (** write half a polynomial *)
    ; clear_irq : 'a (** for one clock, with no ack *)
    ; address : 'a
    ; id : 'a (** of a queue or a thread *)
    ; data : 'a
    }
  [@@deriving hardcaml]
end

module Answer : sig
  type 'a t =
    { ack : 'a
    ; started : 'a
    ; done_ : 'a (** a read ends, with [valid] and [data] *)
    ; valid : 'a
    ; data : 'a
    }
  [@@deriving hardcaml]
end

module Status : sig
  type 'a t =
    { alive : 'a
    ; solo : 'a
    ; late : 'a
    ; words : 'a (** queues with a word *)
    ; room : 'a (** queues with room for one *)
    ; tape : 'a
    ; irq : 'a
    }
  [@@deriving hardcaml]
end

module I : sig
  type 'a t =
    { clocking : 'a Async_clocking.t
    ; sck : 'a (** these three come straight from pads *)
    ; cs_n : 'a
    ; mosi : 'a
    ; answer : 'a Answer.t
    ; status : 'a Status.t
    }
  [@@deriving hardcaml]
end

module O : sig
  type 'a t =
    { miso : 'a
    ; request : 'a Request.t
    }
  [@@deriving hardcaml]
end

val hierarchical : Scope.t -> Interface.Create_fn(I)(O).t
