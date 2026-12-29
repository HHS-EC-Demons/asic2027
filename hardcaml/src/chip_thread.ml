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

let create ~id scope (i : _ I.t) : _ O.t =
  let open Always in
  let spec = Async_clocking.to_spec i.clocking in
  let reg = Variable.reg spec in
  let%hw_var alive = reg ~width:1 in
  let%hw_var fill = reg ~width:1 in
  let%hw_var root =
    Variable.reg spec ~width:4 ~reset_to:(Bits.of_unsigned_int ~width:4 id)
  in
  let%hw_var pc = reg ~width:9 in
  let%hw_var late = reg ~width:1 in
  let%hw.Block.Of_always blocked = Block.Of_always.reg spec in
  let%hw_var detail = reg ~width:3 in
  let%hw_var woke = reg ~width:1 in
  let%hw.Context.Of_always context =
    let reset_to =
      { (Context.map Context.port_widths ~f:Bits.zero) with pins = Bits.ones 15 }
    in
    Context.Of_always.reg spec ~reset_to
  in
  (* a burst *)
  let%hw_var run = reg ~width:1 in
  let%hw_var stream = reg ~width:1 in
  let%hw_var at_once = reg ~width:1 in
  let%hw_var port_failed = reg ~width:1 in
  let%hw_var event_a = reg ~width:12 in
  let%hw_var event_b = reg ~width:12 in
  let%hw_var on_b = reg ~width:1 in
  let%hw_var stuffed = reg ~width:1 in
  let%hw_var rounds = reg ~width:4 in
  let%hw_var left = reg ~width:5 in
  let%hw_var shift = reg ~width:16 in
  (* one clock ago *)
  let%hw_var last_in = reg ~width:1 in
  let%hw_var last_ck = reg ~width:1 in
  let%hw_var rewired = reg ~width:1 in
  let%hw_var seen = reg ~width:1 in
  let { I.execute; write_back; _ } = i in
  let now = Context.Of_always.value context in
  let line = now.line in
  let io_is = Isa.Io_state.Of_signal.is line.io_state in
  let pins = Isa.Pins.Of_signal.unpack now.pins in
  let mode = Isa.Mode.Of_signal.unpack now.mode in
  let guard = Isa.Guard.Of_signal.unpack now.guard in
  (* wires as this thread sees these *)
  let level_of wire = mux wire (bits_lsb i.pin @ [ vdd ]) in
  let data_in = level_of pins.data_in ^: mode.inv_in in
  let ck = level_of pins.clock ^: mode.inv_ck in
  let on_tape wire =
    mode.tape &: ~:(rewired.value) &: (drop_bottom wire ~width:2 ==:. 5)
  in
  (* a change on tape lasts until a burst has looked at it, or through old settings *)
  let level_before wire ~inverted ~last =
    let tape = mux2 seen.value i.pin.:[23, 20] i.step.before in
    let level = mux (sel_bottom wire ~width:2) (bits_lsb tape) in
    mux2 (on_tape wire) (level ^: inverted) last
  in
  let data_before = level_before pins.data_in ~inverted:mode.inv_in ~last:last_in.value in
  let ck_before = level_before pins.clock ~inverted:mode.inv_ck ~last:last_ck.value in
  let ck_edge =
    (* no edge is one which only comes from other wires of tape *)
    let other_wires = on_tape pins.clock &: i.step.other &: ~:(seen.value) in
    (ck <>: ck_before) &: ~:other_wires
  in
