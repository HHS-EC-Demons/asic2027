open! Core
open! Hardcaml
open! Signal

module Request = struct
  type 'a t =
    { imem : 'a
    ; read : 'a
    ; write : 'a
    ; push : 'a
    ; pull : 'a
    ; start : 'a
    ; stop : 'a
    ; register : 'a
    ; poly : 'a
    ; clear_irq : 'a
    ; address : 'a [@bits 10]
    ; id : 'a [@bits 4]
    ; data : 'a [@bits 16]
    }
  [@@deriving hardcaml]
end

module Answer = struct
  type 'a t =
    { ack : 'a
    ; started : 'a
    ; done_ : 'a
    ; valid : 'a
    ; data : 'a [@bits 16]
    }
  [@@deriving hardcaml]
end

module Status = struct
  type 'a t =
    { alive : 'a [@bits 16]
    ; solo : 'a [@bits 16]
    ; late : 'a [@bits 16]
    ; words : 'a [@bits 8]
    ; room : 'a [@bits 8]
    ; tape : 'a [@bits 12]
    ; irq : 'a
    }
  [@@deriving hardcaml]
end

module I = struct
  type 'a t =
    { clocking : 'a Async_clocking.t
    ; sck : 'a
    ; cs_n : 'a
    ; mosi : 'a
    ; answer : 'a Answer.t
    ; status : 'a Status.t
    }
  [@@deriving hardcaml]
end

module O = struct
  type 'a t =
    { miso : 'a
    ; request : 'a Request.t
    }
  [@@deriving hardcaml]
end
