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
    Util.any_of (Of_signal.is command) [ Read_data; Pull; Read_status; Read_registers ]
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

let create scope ({ clocking; sck; cs_n; mosi; answer; status } : _ I.t) : _ O.t =
  let open Always in
  let spec = Async_clocking.to_spec clocking in
  (* two flops settle each outside level, and sck gets a third one to find its edges *)
  let shift_in ?reset_to pin ~width =
    reg_fb spec ?reset_to ~width ~f:(fun levels -> lsbs levels @: pin)
  in
  let%hw sck_levels = shift_in sck ~width:3 in
  let%hw cs_n_levels = shift_in cs_n ~width:2 ~reset_to:(Bits.ones 2) in
  let%hw mosi_levels = shift_in mosi ~width:2 in
  let rises = sck_levels.:(1) &: ~:(sck_levels.:(2)) in
  let reg = Variable.reg spec in
  let%hw.Phase.Of_always phase = Phase.Of_always.reg spec in
  let%hw.Command.Of_always command = Command.Of_always.reg spec in
  let%hw_var bits_seen = reg ~width:5 in
  let%hw_var received = reg ~width:16 in
  let%hw_var to_send = reg ~width:16 in
  let%hw_var good = reg ~width:1 in
  let%hw_var miso = reg ~width:1 in
  let%hw.Request.Of_always request = Request.Of_always.reg spec in
  let word = lsbs received.value @: msb mosi_levels in
  let phase_is = Phase.Of_signal.is (Phase.Of_always.value phase) in
  let is_now = Command.Of_signal.is (Command.Of_always.value command) in
  let is_read = Command.is_read (Command.Of_always.value command) in
  let next_word = [ bits_seen <--. 0; incr request.address ] in
  let take_command =
    let next = Command.Of_signal.of_raw word.:[7, 4] in
    [ bits_seen <--. 0
    ; Command.Of_always.assign command next
    ; request.id <-- word.:[3, 0]
    ; request.address <--. 0
    ; request.read <-- gnd (* a last word of tape found no free clock *)
    ; request.write <-- gnd
    ; Phase.Of_always.assign
        phase
        Phase.Of_signal.(mux2 (Command.has_address next) (of_enum Address) (of_enum Data))
    ]
  in
  let take_address =
    [ bits_seen <--. 0
    ; request.address <-- word.:[9, 0]
    ; Phase.Of_always.assign phase (Phase.Of_signal.of_enum Data)
    ]
  in
  let seen n = bits_seen.value ==:. n in
  (* a host reads on this edge, so a next bit leaves now and has a whole period to arrive *)
  let send_bit =
    [ when_ (seen 5) [ request.read <-- gnd ] (* tape had no free clock *)
    ; if_ (seen 6) [ miso <-- good.value ]
      @@ elif
           (bits_seen.value >=:. 7 &: ~:(seen 23))
           [ miso <-- msb to_send.value; to_send <-- sll to_send.value ~by:1 ]
           [ miso <-- gnd ]
    ]
  in
  (* 8 clocks to fetch, last of which carries a valid flag, then 16 data bits *)
  let start_read =
    [ good <-- gnd
    ; request.read <-- is_now Read_data
    ; request.pull <-- is_now Pull
    ; request.register <-- is_now Read_registers
    ; when_
        (is_now Read_status)
        [ to_send <-- status_word status ~address:request.address.value
        ; good <-- vdd (* an irq raised right now stays for a next read *)
        ; request.clear_irq <-- (request.address.value.:[2, 0] ==:. 4 &: status.irq)
        ]
    ]
  in
  let take_word =
    [ bits_seen <--. 0
    ; request.data <-- word
    ; request.imem <-- is_now Write_program
    ; request.write <-- is_now Write_data
    ; request.push <-- is_now Push
    ; request.start <-- is_now Start
    ; request.stop <-- is_now Stop
    ; request.poly <-- is_now Write_polynomials
    ]
  in
  let pulses =
    let { Request.imem; read; write; push; pull; start; stop; register; poly; _ } =
      request
    in
    [ imem; read; write; push; pull; start; stop; register; poly ]
  in
  compile
    [ request.clear_irq <-- gnd
    ; when_ answer.started [ request.start <-- gnd ]
    ; when_
        answer.ack
        [ proc (List.map pulses ~f:(fun pulse -> pulse <-- gnd))
        ; when_
            (request.imem.value |: request.write.value |: request.poly.value)
            [ incr request.address ]
        ]
    ; when_
        answer.done_
        [ to_send <-- mux2 answer.valid answer.data (zero 16); good <-- answer.valid ]
    ; if_
        (msb cs_n_levels)
        [ Phase.Of_always.assign phase (Phase.Of_signal.of_enum Command)
        ; bits_seen <--. 0
        ; miso <-- gnd
        ]
      @@ elif
           rises
           [ received <-- word
           ; incr bits_seen
           ; if_ (phase_is Command) [ when_ (seen 7) take_command ]
             @@ elif (phase_is Address) [ when_ (seen 15) take_address ]
             @@ elif
                  is_read
                  [ proc send_bit; when_ (seen 0) start_read; when_ (seen 23) next_word ]
             @@ [ when_ (seen 15) take_word ]
           ]
      @@ []
    ];
  { miso = miso.value; request = Request.Of_always.value request }
;;

let hierarchical scope =
  let module Scoped = Hierarchy.In_scope (I) (O) in
  Scoped.hierarchical ~scope ~name:"host" create
;;
