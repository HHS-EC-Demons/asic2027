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

module Command = struct
  module Cases = struct
    type t =
      | Nothing
      | Write_program
      | Write_data
      | Read_data
      | Push
      | Pull
      | Start
      | Stop
      | Read_status
      | Read_registers
      | Write_polynomials
    [@@deriving sexp_of, compare ~localize, enumerate]
  end

  include Enum.Make_binary (Cases)

  let has_address command =
    Util.any_of
      (Of_signal.is command)
      [ Write_program; Write_data; Read_data; Read_registers; Write_polynomials ]
  ;;

  let is_read command =
    Util.any_of
      (Of_signal.is command)
      [ Read_data; Pull; Read_status; Read_registers ]
  ;;
end

module Phase = struct
  module Cases = struct
    type t =
      | Command
      | Address
      | Data
    [@@deriving sexp_of, compare ~localize, enumerate]
  end

  include Enum.Make_binary (Cases)
end

let status_word ({ alive; solo; late; words; room; tape; irq } : _ Status.t) ~address =
  let version = of_hex ~width:16 "2027" in
  mux
    address.:[2, 0]
    [ alive
    ; solo
    ; late
    ; room @: words
    ; uextend irq ~width:16
    ; version
    ; uextend tape ~width:16
    ; version
    ]
;;
