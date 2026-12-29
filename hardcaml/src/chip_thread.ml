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

let is_edge trigger = Util.any_of (Isa.Trigger.Of_signal.is trigger) [ Rise; Fall; Edge ]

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
  (* levels for this thread, real or from tape *)
  let level_of wire = mux wire (bits_lsb i.pin @ [ vdd ]) in
  let data_in = level_of pins.data_in ^: mode.inv_in in
  let ck = level_of pins.clock ^: mode.inv_ck in
  let on_tape wire =
    mode.tape &: ~:(rewired.value) &: (drop_bottom wire ~width:2 ==:. 5)
  in
  (* a change on tape stays new until a burst has run, except right after new settings *)
  let level_before wire ~inverted ~last =
    let tape = mux2 seen.value i.pin.:[23, 20] i.step.before in
    let level = mux (sel_bottom wire ~width:2) (bits_lsb tape) in
    mux2 (on_tape wire) (level ^: inverted) last
  in
  let data_before = level_before pins.data_in ~inverted:mode.inv_in ~last:last_in.value in
  let ck_before = level_before pins.clock ~inverted:mode.inv_ck ~last:last_ck.value in
  let%hw ck_edge =
    (* no edge is one which only comes from other wires of tape *)
    let other_wires = on_tape pins.clock &: i.step.other &: ~:(seen.value) in
    ck <>: ck_before &: ~:other_wires
  in
  (* trigger *)
  let a = Isa.Event.Of_signal.unpack event_a.value in
  let b = Isa.Event.Of_signal.unpack event_b.value in
  let has_b = ~:(Isa.Trigger.Of_signal.is b.trigger Unset) in
  let event = Isa.Event.Of_signal.mux2 on_b.value b a in
  let trigger = Isa.Trigger.Of_signal.(mux2 at_once.value (of_enum Now) event.trigger) in
  let on_edge = is_edge trigger in
  let on_high = Isa.Trigger.Of_signal.is trigger High in
  let on_time = Util.any_of (Isa.Trigger.Of_signal.is trigger) [ P; Q ] in
  let is_due = ~:(msb now.since) in
  let is_overdue = is_due &: any_bit_set now.since in
  (* counting stops at 65534, or up to 254 sooner in tape time, which moves in steps *)
  let is_far =
    is_due
    &: all_bits_set now.since.:[15, 8]
    &: (mode.tape |: all_bits_set now.since.:[7, 1])
  in
  (* a step of play went past this event, so levels from before this step count *)
  let passed =
    mode.tape &: i.step.wide &: is_overdue &: (on_time |: (on_high &: ck_before))
  in
  let%hw fires =
    Isa.Trigger.Of_signal.match_
      trigger
      [ Unset, vdd
      ; Now, vdd
      ; P, is_due
      ; Q, is_due
      ; Rise, ck_edge &: ck
      ; Fall, ck_edge &: ~:ck
      ; Edge, ck_edge
      ; High, ck &: is_due |: passed
      ]
  in
  (* edges read data from one clock earlier, before its sender can change *)
  let level = mux2 (on_edge |: passed) data_before data_in in
  let bit_in = mux2 mode.nrzi (level ==: line.last_get) level in
  let line_out = line.data_level ^: mode.inv_out in
  let index =
    let left = lsbs left.value in
    mux2 mode.lsb (rounds.value +:. 1 -: left) (left -:. 1)
  in
  (* bit stuffing *)
  let sends = puts a |: (has_b &: puts b) in
  let receives = a.get |: (has_b &: b.get) in
  let uses_bit event = mux2 sends (puts event) event.Isa.Event.get in
  (* a second event of a round goes on with a bit of its first one, stuffed or not *)
  let again = on_b.value &: uses_bit a in
  let takes_bit = uses_bit event &: ~:again in
  let stuffs = any_bit_set mode.stuff in
  let owes = stuffs &: (line.equal_bits ==: mode.stuff) in
  let stuffed_bit = mode.same &: ~:(line.last_bit) in
  let bit_out =
    let bit = mux index (bits_lsb shift.value) in
    mux2
      again
      (mux2 stuffed.value line.last_bit bit)
      (mux2 (owes &: (sends |: receives)) stuffed_bit bit)
  in
  let bit = mux2 sends bit_out bit_in in
  let equal_bits =
    let one_more = line.equal_bits +:. 1 in
    let goes_on = any_bit_set line.equal_bits &: (bit ==: line.last_bit) in
    let counted =
      mux2 mode.same (mux2 goes_on one_more (one 3)) (mux2 bit one_more (zero 3))
    in
    mux2 ~:takes_bit line.equal_bits
    @@ mux2 ~:stuffs (zero 3)
    @@ mux2 owes (uextend mode.same ~width:3) counted
  in
  let will_owe = stuffs &: (sends |: receives) &: (equal_bits ==: mode.stuff) in
  let is_stuffed = mux2 takes_bit owes stuffed.value in
  (* claims *)
  let%hw claim_fails =
    let wrong_stuffing = ~:sends &: takes_bit &: owes &: (bit_in <>: stuffed_bit) in
    let claim =
      Isa.Claim.Of_signal.match_
        event.claim
        [ Nothing, gnd
        ; Is_low, level
        ; Is_high, ~:level
        ; Is_out, level <>: line_out
        ; Is_match, bit_in <>: bit_out
        ; Is_same, level <>: line.last_get
        ; Is_flip, level ==: line.last_get
        ; Is_pair, level ==: mux2 passed ck_before ck
        ]
    in
    claim |: wrong_stuffing
  in
  let guarded = guard.on &: (level_of guard.wire ==: guard.level) in
  let limited = mode.limit &: on_edge in
  (* a deadline is over, so no edge counts *)
  let stale = limited &: is_overdue in
  let misses = limited &: is_due &: ~:fires |: stale in
  (* for a claim of same on an edge no level may change before this edge *)
  let moved =
    on_edge &: Isa.Claim.Of_signal.is event.claim Is_same &: (level <>: line.last_get)
  in
  let%hw port_fails =
    run.value &: (guarded |: misses |: moved |: (fires &: claim_fails))
  in
  let%hw goes = run.value &: fires &: ~:claim_fails &: ~:guarded &: ~:stale in
  let instruction_fails = execute.valid &: execute.claim_fails in
  let refute = alive.value &: (port_fails |: instruction_fails) in
  let stays = refute &: ~:(i.die) in
  (* last of a family where every guess was wrong *)
  let fell = stays &: ~:(i.solo) in
  (* next position *)
  let round_ends = on_b.value |: ~:has_b in
  let moves_bit = ~:is_stuffed &: any_bit_set left.value in
  let left_after = left.value -: uextend moves_bit ~width:5 in
  let%hw word_ends = round_ends &: no_bits_set left_after &: ~:will_owe in
  let ends = word_ends &: ~:(stream.value &: (~:sends |: io_is Out)) in
  let starts = execute.valid &: execute.starts in
  (* count from last event, or up to a next one while running *)
  let edge_moves_event = run.value &: mode.sync &: on_time &: ck_edge &: ~:fires in
  let high_starts_again = run.value &: on_high &: ~:ck &: ~:passed in
  let next =
    starts |: (~:port_fails &: (goes &: ~:ends |: edge_moves_event |: high_starts_again))
  in
  let event_now = next |: port_fails |: goes in
  let delay =
    let next_trigger =
      Isa.Trigger.Of_signal.(
        mux2
          starts
          (mux2 execute.burst.at_once (of_enum Now) execute.burst.first.trigger)
          (mux2 round_ends a.trigger b.trigger))
    in
    let after = Isa.Trigger.Of_signal.is next_trigger in
    let p = high_starts_again |: (~:edge_moves_event &: Util.any_of after [ P; High ]) in
    let q =
      edge_moves_event
      |: (~:high_starts_again &: (after Q |: (mode.limit &: is_edge next_trigger)))
    in
    (* after so long any event is overdue *)
    let waits = next &: ~:(starts &: is_far) in
    mux2 (waits &: p) now.p (zero 16) |: mux2 (waits &: q) now.q (zero 16)
  in
  let since =
    let from_now =
      run.value &: (edge_moves_event |: high_starts_again |: ~:(on_time |: on_high))
    in
    (* after a failed claim time counts from its due clock *)
    let was_due = misses |: (fires &: (on_time |: on_high)) in
    let clears = event_now &: (is_far |: mux2 port_fails ~:was_due from_now) in
    (* a step of play ends at a change, so its last clock is where high begins to count *)
    let in_tape_time = mode.tape &: ~:(high_starts_again &: ~:port_fails) in
    let clocks =
      mux2 (is_far &: ~:event_now) (zero 8) @@ mux2 in_tape_time i.step.clocks (one 8)
    in
    let lag = fill.value &: i.fill_lag &: ~:is_far in
    mux2 clears (zero 17) now.since
    -: ue delay
    +: uextend clocks ~width:17
    +: uextend lag ~width:17
  in
  (* drive *)
  let data_action = Isa.Data_action.Of_signal.is event.data in
  let clock_action = Isa.Clock_action.Of_signal.is event.clock in
  let drives_data = goes &: ~:(data_action Nothing) in
  let drives_clock = goes &: (~:(clock_action Nothing) |: (mode.diff &: drives_data)) in
  let new_level =
    let coded bit = mux2 mode.nrzi (line_out ==: bit) bit in
    Isa.Data_action.Of_signal.match_
      event.data
      [ Nothing, ~:line_out
      ; Put, coded bit_out
      ; Put_inverse, coded ~:bit_out
      ; Low, gnd
      ; High, vdd
      ; Release, vdd
      ; Copy, level
      ; Flip, ~:line_out
      ]
  in
  (* only a lone survivor in real time reaches a wire, others stay pending *)
  let may_write = alive.value &: i.act in
  let write ~drives ~pending ~level ~release ~inverted ~old_level ~old_drive ~index =
    let level = level ^: inverted in
    { Wires.Write.valid = may_write &: (drives |: pending)
    ; level = mux2 drives level old_level
    ; drive = mux2 drives ~:(release |: (mode.od &: level)) old_drive
    ; index
    }
  in
  let data =
    write
      ~drives:drives_data
      ~pending:line.data_pending
      ~level:new_level
      ~release:(data_action Release)
      ~inverted:mode.inv_out
      ~old_level:line.data_level
      ~old_drive:line.data_drive
      ~index:pins.data_out
  in
  let clock =
    let follows = clock_action Nothing in
    write
      ~drives:drives_clock
      ~pending:line.clock_pending
      ~level:(mux2 follows ~:new_level ~:(clock_action Low))
      ~release:(mux2 follows (data_action Release) (clock_action Release))
      ~inverted:mode.inv_ck
      ~old_level:line.clock_level
      ~old_drive:line.clock_drive
      ~index:pins.clock
  in
  (* words *)
  let delivers = goes &: word_ends &: receives in
  let received =
    let place = binary_to_onehot index in
    let with_bit = mux2 bit_in (shift.value |: place) (shift.value &: ~:place) in
    mux2 (event.get &: moves_bit) with_bit shift.value
  in
  let next_word = mux2 (io_is Out) now.io (zero 16) in
  (* blocked or ready *)
  let blocked_on = Block.Of_signal.is (Block.Of_always.value blocked) in
  let wakes =
    let is_ours = i.queue.queue ==: detail.value in
    Block.Of_signal.match_
      (Block.Of_always.value blocked)
      [ Nothing, gnd
      ; Port, ~:(run.value) |: port_failed.value
      ; Word, io_is In |: port_failed.value
      ; Unsent, io_is Empty |: (io_is In &: ~:(run.value)) |: port_failed.value
      ; Alone, mux2 (lsb detail.value) i.act i.solo
        (* run again after a failed stream *)
      ; Queue_empty, i.queue.pushed &: is_ours |: (port_failed.value &: stream.value)
      ; Queue_full, i.queue.pulled &: is_ours
      ; Slot, i.freed
      ]
  in
  (* tape stops while a listener is busy between bursts, or blocked on a full queue *)
  let hold =
    let is_busy =
      ~:(run.value) &: Util.any_of blocked_on [ Nothing; Port; Word; Unsent ]
    in
    let holds_word = stream.value &: io_is In &: blocked_on Nothing in
    mode.tape
    &: (alive.value |: fill.value)
    &: (is_busy |: holds_word |: blocked_on Queue_full)
  in
  let clear variables = proc (List.map variables ~f:(fun v -> v <-- gnd)) in
  let block_on reason = Block.Of_always.assign blocked (Block.Of_signal.of_enum reason) in
  let set_io state =
    Isa.Io_state.(Of_always.assign context.line.io_state (Of_signal.of_enum state))
  in
  let load =
    [ alive <-- i.load.fresh
    ; fill <-- ~:(i.load.fresh)
    ; root <-- i.load.root
    ; pc <-- i.load.pc
    ; block_on Nothing
    ; clear [ late; woke; run; stream; at_once; port_failed; on_b; stuffed ]
    ; context.x <-- uextend i.load.number ~width:16
    ; context.pins <-- ones 15
    ; context.mode <-- i.load.tape @: zero 13
    ; context.guard <--. 0
    ; context.since <--. 0
    ; Line.Of_always.assign context.line (Line.Of_signal.zero ())
    ; seen <-- (i.load.seen &: ~:(i.load.fresh) &: ~:(i.step.moves) &: ~:(i.rewind))
    ]
  in
  let writes target =
    write_back.valid &: Isa.Register.Of_signal.is write_back.target target
  in
  let word = write_back.data in
  let write_registers =
    [ when_ (execute.valid &: execute.takes_io) [ set_io Empty ]
    ; when_
        write_back.valid
        [ Isa.Register.Of_always.match_
            ~default:[]
            write_back.target
            [ X, [ context.x <-- word ]
            ; Y, [ context.y <-- word ]
            ; Z, [ context.z <-- word ]
            ; P, [ context.p <-- word ]
            ; Q, [ context.q <-- word ]
            ; Io, [ context.io <-- word; set_io Out ]
            ; H, [ context.h <-- sel_bottom word ~width:9 ]
            ; Pins, [ context.pins <-- sel_bottom word ~width:15 ]
            ; Mode, [ context.mode <-- sel_bottom word ~width:14 ]
            ; Guard, [ context.guard <-- sel_bottom word ~width:7 ]
            ]
        ]
    ; when_ write_back.y_valid [ context.y <-- write_back.y ]
    ]
  in
  let start_burst =
    let { Isa.Burst.first
        ; second
        ; rounds = count
        ; stream = streams
        ; at_once = no_wait
        ; _
        }
      =
      execute.burst
    in
    [ run <-- vdd
    ; stream <-- streams
    ; at_once <-- no_wait
    ; rounds <-- count
    ; left <-- ue count +:. 1
    ; event_a <-- Isa.Event.Of_signal.pack first
    ; event_b <-- Isa.Event.Of_signal.pack second
    ; clear [ on_b; stuffed ]
    ; shift <-- next_word
    ; when_ (io_is Out) [ set_io Empty ]
    ]
  in
  let fire =
    [ at_once <-- gnd
    ; on_b <-- ~:round_ends
    ; stuffed <-- (is_stuffed &: ~:round_ends)
    ; context.line.equal_bits <-- equal_bits
    ; when_ (takes_bit &: stuffs) [ context.line.last_bit <-- bit ]
    ; when_ event.get [ context.line.last_get <-- level ]
    ; shift <-- received
    ; when_ round_ends [ left <-- left_after ]
    ; when_
        word_ends
        [ when_ ends [ run <-- gnd ]
        ; left <-- ue rounds.value +:. 1
        ; shift <-- next_word
        ; if_ receives [ context.io <-- received; set_io In ]
          @@ elif (io_is Out) [ set_io Empty ] []
        ]
    ]
  in
  let run_burst =
    [ if_ starts start_burst @@ elif port_fails [ run <-- gnd ] @@ elif goes fire []
      (* an event on this clock still counts its bit *)
    ; when_ (execute.valid &: execute.idle) [ run <-- gnd; set_io Empty ]
    ; when_ (edge_moves_event &: ~:port_fails) [ on_b <-- has_b ]
    ; context.line.data_level <-- mux2 fell line.data_sent data.level
    ; context.line.data_drive <-- data.drive
    ; context.line.clock_level <-- clock.level
    ; context.line.clock_drive <-- clock.drive
    ; when_ data.valid [ context.line.data_sent <-- data.level ]
    ; context.line.data_pending
      <-- (~:(i.act) &: ~:fell &: (line.data_pending |: drives_data))
    ; context.line.clock_pending
      <-- (~:(i.act) &: ~:fell &: (line.clock_pending |: drives_clock))
    ; when_ (writes Mode) [ context.line.equal_bits <--. 0 ]
    ]
  in
  let%hw is_late =
    let fires_late =
      (* even if its claim fails *)
      run.value &: fires &: ~:guarded &: on_time &: ~:(mode.tape) &: any_bit_set now.since
    in
    let word_lost =
      delivers
      &: io_is In
      &: ~:(execute.valid &: execute.takes_io)
      |: (writes Io &: (delivers |: (io_is In &: ~:(write_back.over))))
    in
    fires_late |: word_lost
  in
  let flow =
    [ when_ is_late [ late <-- vdd ]
    ; if_
        execute.valid
        [ unless execute.blocks [ pc <-- execute.next_pc ]
        ; Block.Of_always.assign
            blocked
            Block.Of_signal.(
              mux2 execute.blocks execute.reason
              @@ mux2 (execute.starts &: ~:(execute.burst.stream)) (of_enum Port)
              @@ of_enum Nothing)
        ; detail <-- execute.detail
        ; woke <-- gnd
        ; when_ execute.to_handler [ pc <-- now.h; port_failed <-- gnd ]
        ; when_ execute.idle [ port_failed <-- gnd ]
        ]
      @@ elif
           wakes
           [ block_on Nothing
           ; woke <-- (blocked_on Alone &: lsb detail.value)
           ; when_ port_failed.value [ stream <-- gnd ]
           ]
           []
    ; when_
        stays
        [ if_
            (port_fails &: stream.value &: ~:instruction_fails)
            [ port_failed <-- ~:(execute.valid &: execute.idle) ]
            [ pc <-- now.h ]
        ]
    ]
  in
  (* a copy also gets these beside its registers, and starts with its last pair *)
  let fill_rest =
    when_
      fill.value
      [ when_ (writes Pins) [ context.since <-- msb word @: write_back.y ]
      ; when_ (writes H) [ context.guard <-- sel_top word ~width:7 ]
      ; when_
          (writes Mode)
          [ sel_bottom write_back.y ~width:14
            |> Line.Of_signal.unpack
            |> Line.Of_always.assign context.line
          ; alive <-- vdd
          ; fill <-- gnd
          ]
      ]
  in
  compile
    [ if_ i.load.valid load
      @@ List.concat
           [ [ last_in <-- data_in
             ; last_ck <-- ck
             ; rewired <-- (writes Pins |: writes Mode)
             ; seen
               <-- mux2 i.rewind run.value (~:(i.step.moves) &: (seen.value |: run.value))
             ; context.since <-- since
             ]
           ; write_registers
           ; run_burst
           ; flow
           ; [ fill_rest
             ; when_
                 (i.die |: (execute.valid &: execute.halt))
                 [ clear [ alive; fill; run ] ]
             ]
           ]
    ];
  { alive = alive.value
  ; fill = fill.value
  ; root = root.value
  ; context = now
  ; refute
  ; ready = alive.value &: blocked_on Nothing
  ; pc = pc.value
  ; run = run.value
  ; port_failed = port_failed.value
  ; hold
    (* older pin changes go out before a pin instruction, which runs even if another
       listener has stopped tape since *)
  ; pin_ok = woke.value |: (i.act &: ~:(line.data_pending) &: ~:(line.clock_pending))
  ; late = late.value
  ; seen = seen.value
  ; data
  ; clock
  }
;;

let hierarchical ~id scope =
  let module Scoped = Hierarchy.In_scope (I) (O) in
  Scoped.hierarchical
    ~scope
    ~instance:[%string "slot_%{id#Int}"]
    ~name:"thread"
    (create ~id)
;;
