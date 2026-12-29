open! Core
open! Hardcaml
open! Signal

module Step = struct
  type 'a t =
    { clocks : 'a [@bits 8]
    ; moves : 'a
    ; before : 'a [@bits 4]
    ; wide : 'a
    ; other : 'a
    }
  [@@deriving hardcaml]
end

module Access = struct
  type 'a t =
    { request : 'a
    ; write : 'a
    ; address : 'a [@bits 9]
    ; data : 'a [@bits 16]
    }
  [@@deriving hardcaml]
end

module I = struct
  type 'a t =
    { clocking : 'a Async_clocking.t
    ; pin : 'a [@bits 20]
    ; mark : 'a
    ; heard : 'a
    ; group : 'a [@bits 2]
    ; back : 'a
    ; speed : 'a [@bits 3]
    ; hold : 'a
    ; looked : 'a
    ; host : 'a Access.t
    }
  [@@deriving hardcaml]
end

module O = struct
  type 'a t =
    { now : 'a [@bits 16]
    ; levels : 'a [@bits 4]
    ; step : 'a Step.t
    ; live : 'a
    ; marked : 'a
    ; lost : 'a
    ; head : 'a [@bits 9]
    ; ack : 'a
    ; q : 'a [@bits 16]
    }
  [@@deriving hardcaml]
end

(* one word of tape *)
module Change = struct
  type 'a t =
    { clocks : 'a [@bits 11] (* since a change before *)
    ; coarse : 'a (* counted in steps of 64 *)
    ; levels : 'a [@bits 4]
    }
  [@@deriving hardcaml]

  let clocks { clocks; coarse; levels = _ } =
    mux2 coarse (clocks @: zero 6) (uextend clocks ~width:17)
  ;;

  (* long waits lose detail *)
  let create ~clocks ~levels =
    let coarse = any_bit_set clocks.:[16, 11] in
    { clocks = mux2 coarse clocks.:[16, 6] clocks.:[10, 0]; coarse; levels }
  ;;
end

module Moment = struct
  type 'a t =
    { word : 'a [@bits 9] (* next change to come *)
    ; clocks : 'a [@bits 17] (* since last one *)
    ; levels : 'a [@bits 4]
    ; before : 'a [@bits 4]
    }
  [@@deriving hardcaml]
end

let create ~build_mode scope (i : _ I.t) : _ O.t =
  let open Always in
  let spec = Async_clocking.to_spec i.clocking in
  let reg = Variable.reg spec in
  (* recorder *)
  let%hw_var on = reg ~width:1 in
  let%hw_var recorded = reg ~width:2 in
  let%hw_var last_levels = reg ~width:4 in
  let%hw_var clocks = reg ~width:17 in
  let%hw_var head = reg ~width:9 in
  let%hw_var first = reg ~width:9 in
  let%hw_var turns = reg ~width:1 in
  let%hw_var lost = reg ~width:1 in
  let%hw_var has_mark = reg ~width:1 in
  let%hw.Moment.Of_always mark = Moment.Of_always.reg spec in
  let levels_now =
    mux
      (mux2 i.mark i.group recorded.value)
      [ i.pin.:[3, 0]; i.pin.:[7, 4]; i.pin.:[11, 8]; i.pin.:[19, 16] ]
  in
  let starts = i.mark &: ~:(on.value &: (i.group ==: recorded.value)) in
  let record = starts |: (on.value &: (levels_now <>: last_levels.value)) in
  (* very long waits stop counting *)
  let clocks_now = mux2 (all_bits_set clocks.value) clocks.value (clocks.value +:. 1) in
  let next_head = head.value +:. 1 in
  let on_tape = has_mark.value &: (next_head <>: mark.word.value) in
  (* player *)
  let%hw_var live = Variable.reg spec ~width:1 ~reset_to:Bits.vdd in
  let%hw_var pace = Variable.reg spec ~width:3 ~reset_to:(Bits.of_string "011") in
  let%hw_var now = reg ~width:16 in
  let%hw_var wide = reg ~width:1 in
  let%hw_var other = reg ~width:1 in
  let%hw_var fetched = reg ~width:1 in
  let%hw_var ready = reg ~width:1 in
  let%hw_var next_change = reg ~width:16 in
  let%hw.Moment.Of_always play = Moment.Of_always.reg spec in
  let loses = record &: ~:(live.value) &: (next_head ==: play.word.value) in
  let behind = play.word.value <>: head.value in
  let fetch =
    ~:(live.value) &: behind &: ~:(ready.value) &: ~:(fetched.value) &: ~:record
  in
  let stops = live.value &: i.hold &: on.value in
  let plays = ~:(live.value) &: ~:(i.hold) &: (~:behind |: ready.value) in
  let step = binary_to_onehot pace.value in
  let next = Change.Of_signal.unpack next_change.value in
  let left =
    ue (mux2 behind (Change.clocks next) clocks.value) -: ue play.clocks.value
  in
  let ends = left <=+ uextend step ~width:18 in
  let catches_up = plays &: ends &: ~:behind in
  let still = i.back |: stops in
  let moves = ~:still &: (live.value |: plays) in
  let clocks_passed =
    let played = mux2 (msb left) (zero 8) (mux2 ends left.:[7, 0] step) in
    mux2 still (zero 8)
    @@ mux2 live.value (one 8)
    @@ mux2 plays (played +: uextend catches_up ~width:8) (zero 8)
  in
  let turns_to_other_wires =
    (starts &: (live.value |: catches_up))
    |: (plays &: ends &: behind &: turns.value &: (play.word.value ==: first.value))
  in
  let marked_moment =
    let start =
      { Moment.word = next_head
      ; clocks = zero 17
      ; levels = levels_now
      ; before = levels_now
      }
    in
    let heard =
      let play = Moment.Of_always.value play in
      { play with before = mux2 (i.looked |: other.value) play.levels play.before }
    in
    let real =
      { Moment.word = head.value
      ; clocks = clocks.value
      ; levels = last_levels.value
      ; before = mux2 i.heard heard.before last_levels.value
      }
    in
    Moment.Of_signal.(
      mux2 starts start @@ mux2 (i.heard &: ~:(live.value)) heard real)
  in
  let ack = i.host.request &: ~:record &: ~:fetch in
