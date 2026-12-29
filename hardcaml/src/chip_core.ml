open! Core
open! Hardcaml
open! Signal
module Thread = Chip_thread

module Decode = struct
  type 'a t =
    { valid : 'a
    ; host : 'a
    ; copy : 'a
    ; tid : 'a [@bits 4]
    ; register : 'a [@bits 4]
    ; pc : 'a [@bits 9]
    }
  [@@deriving hardcaml]
end

module Execute = struct
  type 'a t =
    { valid : 'a
    ; host : 'a
    ; copy : 'a
    ; tid : 'a [@bits 4]
    ; pc : 'a [@bits 9]
    ; instruction : 'a [@bits 32]
    ; a : 'a [@bits 16]
    ; b : 'a [@bits 16]
    ; x : 'a [@bits 16]
    ; y : 'a [@bits 16]
    ; reads_io : 'a
    ; has_word : 'a
    }
  [@@deriving hardcaml]
end

module Memory = struct
  type 'a t =
    { valid : 'a
    ; y_valid : 'a
    ; loads : 'a
    ; host : 'a
    ; copy : 'a
    ; over : 'a
    ; tid : 'a [@bits 4]
    ; target : 'a [@bits 4]
    ; result : 'a [@bits 16]
    ; y : 'a [@bits 16]
    }
  [@@deriving hardcaml]
end

(* 8 queues of 16 words in data memory, with any thread or our host at either end *)
module Queues = struct
  type t =
    { pushed : Always.Variable.t list
    ; pulled : Always.Variable.t list
    }

  let create scope spec =
    let counts () = List.init 8 ~f:(fun _ -> Always.Variable.reg spec ~width:5) in
    let%hw_var_list pushed = counts () in
    let%hw_var_list pulled = counts () in
    { pushed; pulled }
  ;;

  let words t = List.map2_exn t.pushed t.pulled ~f:(fun a b -> a.value -: b.value)
  let has_words t = List.map (words t) ~f:any_bit_set
  let has_room t = List.map (words t) ~f:(fun count -> ~:(msb count))

  let address t ~queue ~push =
    let place counts = mux queue (List.map counts ~f:Always.Variable.value) in
    concat_msb
      [ of_string "01"; queue; lsbs (mux2 push (place t.pushed) (place t.pulled)) ]
  ;;

  let advance t ({ pushed; pulled; queue } : _ Thread.Queue_event.t) =
    let advance_each counts ~valid =
      List.mapi counts ~f:(fun index count ->
        Always.(when_ (valid &: (queue ==:. index)) [ incr count ]))
    in
    Always.proc (advance_each t.pushed ~valid:pushed @ advance_each t.pulled ~valid:pulled)
  ;;
end

(* next slot after [last], going round *)
let round_robin slots ~last ~default =
  let lowest slots ~default =
    priority_select_with_default
      (List.mapi (bits_lsb slots) ~f:(fun slot valid ->
         { With_valid.valid; value = of_unsigned_int ~width:4 slot }))
      ~default
  in
  let later = List.init (width slots) ~f:(fun slot -> last <:. slot) |> concat_lsb in
  lowest (slots &: later) ~default:(lowest slots ~default)
;;

(* a copy gets registers of its parent as 7 instructions which move two each, and a second
   one travels as source [a] on a path which else belongs to [y] *)
let pairs : (Isa.Register.Cases.t * Isa.Register.Cases.t) list =
  [ X, Zero (* never sent *)
  ; Pins, T
  ; Z, Y
  ; P, Zero
  ; Q, Zero
  ; Io, Zero
  ; H, Zero
  ; Mode, Id
  ]
;;

let compute op ~target ~source ~immediate ~number =
  Isa.Compute.Of_signal.pack
    { number = uextend number ~width:16
    ; adds_z = gnd
    ; source
    ; target
    ; immediate
    ; op = Isa.Alu_op.Of_signal.of_enum op
    ; kind = Isa.Kind.Of_signal.of_enum Compute
    }
;;

let copy_instruction ~pair =
  let register_of side =
    Isa.Register.Of_signal.(mux pair (List.map pairs ~f:(fun p -> of_enum (side p))))
  in
  compute
    Move
    ~target:(register_of fst)
    ~source:(register_of snd)
    ~immediate:gnd
    ~number:pair
;;

let host_instruction ~register =
  compute
    Or
    ~target:(Isa.Register.Of_signal.of_enum X)
    ~source:(Isa.Register.Of_signal.of_raw register)
    ~immediate:vdd
    ~number:gnd
;;

let condition ~a ~b (branch : _ Isa.Branch.t) =
  let bit = mux b.:[3, 0] (bits_lsb a) in
  Isa.Condition.Of_signal.match_
    branch.condition
    [ Equal, a ==: b
    ; Not_equal, a <>: b
    ; Below, a <: b
    ; Not_below, a >=: b
    ; Bit_set, bit
    ; Bit_clear, ~:bit
    ; Dec, a <>:. 1
    ; Always, vdd
    ]
;;

let uses_memory (compute : _ Isa.Compute.t) =
  Isa.Kind.Of_signal.is compute.kind Compute
  &: Util.any_of (Isa.Alu_op.Of_signal.is compute.op) [ Load; Store ]
;;

let second_is_register (compute : _ Isa.Compute.t) =
  Isa.Kind.Of_signal.is compute.kind Compute
  &: ~:(uses_memory compute)
  &: ~:(compute.immediate)
;;

let reads_io instruction =
  let compute = Isa.Compute.Of_signal.unpack instruction in
  let second_is_io = sel_bottom compute.number ~width:3 ==:. 5 in
  ~:(Isa.Kind.Of_signal.is compute.kind Burst)
  &: (Isa.Register.Of_signal.is compute.source Io
      |: (second_is_register compute &: second_is_io))
;;

(* first operand, a register, or parts of a thread which only its copies get *)
let operand_a
  source
  ~stage:({ copy; tid; pc; _ } : _ Decode.t)
  ~(thread : _ Thread.O.t)
  ~alone
  ~spawned
  ~pads
  ~now
  ~tape_now
  =
  let context = thread.context in
  let time_of_last_event =
    let mode = Isa.Mode.Of_signal.unpack context.mode in
    mux2 mode.tape tape_now now -: lsbs context.since
  in
  let line_of_copy =
    (* a new thread starts with pending pin changes marked as sent, but rivals share these *)
    let line = context.line in
    { line with
      data_sent = mux2 spawned line.data_level line.data_sent
    ; data_pending = line.data_pending &: ~:spawned
    ; clock_pending = line.clock_pending &: ~:spawned
    }
  in
  let state =
    concat_msb
      [ alone; thread.late; thread.run; Isa.Io_state.to_raw context.line.io_state ]
  in
  Isa.Register.Of_signal.match_
    source
    ~default:(zero 16)
    [ X, context.x
    ; Y, context.y
    ; Z, context.z
    ; P, context.p
    ; Q, context.q
    ; Io, context.io
    ; T, mux2 copy (lsbs context.since) time_of_last_event
    ; Pins, pads
    ; ( Id
      , mux2
          copy
          (uextend (Thread.Line.Of_signal.pack line_of_copy) ~width:16)
          (uextend tid ~width:16) )
    ; Stat, uextend state ~width:16
    ; Pc, uextend pc ~width:16
    ; Now, now
    ]
;;

(* second operand, from a register or from its instruction *)
let operand_b ~copy ~(context : _ Thread.Context.t) instruction =
  let compute = Isa.Compute.Of_signal.unpack instruction in
  let branch = Isa.Branch.Of_signal.unpack instruction in
  let register =
    mux
      (sel_bottom compute.number ~width:3)
      [ context.x
      ; mux2 copy (msb context.since @: context.pins) context.y
      ; context.z
      ; context.p
      ; context.q
      ; context.io
      ; context.guard @: context.h
      ; uextend context.mode ~width:16
      ]
  in
  let compared_with =
    mux2
      (Isa.Condition.Of_signal.is branch.condition Dec)
      (one 16)
      (uextend (branch.number_high @: branch.number_low) ~width:16)
  in
  mux2 (Isa.Kind.Of_signal.is branch.kind Branch) compared_with
  @@ mux2 (uses_memory compute) (mux2 compute.adds_z context.z (zero 16))
  @@ mux2 (second_is_register compute) register compute.number
;;

module Make (Config : Config.S) = struct
  open Config
  module Family = Family.Make (Config)
  module Wires = Wires.Make (Config)

  module I = struct
    type 'a t =
      { clocking : 'a Async_clocking.t
      ; pad_in : 'a [@bits 16]
      ; request : 'a Host.Request.t
      }
    [@@deriving hardcaml]
  end

  module O = struct
    type 'a t =
      { level : 'a [@bits 24]
      ; drive : 'a [@bits 24]
      ; answer : 'a Host.Answer.t
      ; status : 'a Host.Status.t
      }
    [@@deriving hardcaml]
  end

  let create ~build_mode scope ({ clocking; pad_in; request = host } : _ I.t) : _ O.t =
    let open Always in
    let spec = Async_clocking.to_spec clocking in
    let reg = Variable.reg spec in
    let%hw.Decode.Of_always d = Decode.Of_always.reg spec in
    let%hw.Execute.Of_always x = Execute.Of_always.reg spec in
    let%hw.Memory.Of_always m = Memory.Of_always.reg spec in
    let%hw_var now = reg ~width:16 in
    let%hw_var irq = reg ~width:1 in
    let%hw_var host_waits = reg ~width:1 in
    let threads = List.init slots ~f:(fun _ -> Thread.O.Of_signal.wires ()) in
    let of_slot tid f = mux tid (List.map threads ~f) in
    let per_slot f = List.map threads ~f |> concat_lsb in
    let in_tape_time (thread : _ Thread.O.t) =
      (Isa.Mode.Of_signal.unpack thread.context.mode).tape
    in
    let family = Family.O.Of_signal.wires () in
    let tape = Tape.O.Of_signal.wires () in
    let wires = Wires.O.Of_signal.wires () in
    (* copies on their way *)
    let%hw_var pair = reg ~width:3 in
    let%hw_var busy = reg ~width:1 in
    let%hw_var turn = reg ~width:1 in
    let%hw_var parent = reg ~width:4 in
    let%hw_var spawned = reg ~width:1 in
    let sending = any_bit_set pair.value in
    (* pick a thread, round robin *)
    let%hw_var last_tid = reg ~width:4 in
    let%hw ready =
      List.mapi threads ~f:(fun slot thread ->
        let is_in valid tid = valid &: (tid.Variable.value ==:. slot) in
        thread.ready
        &: ~:(is_in (d.valid.value &: ~:(d.copy.value)) d.tid)
        &: ~:(is_in (x.valid.value &: ~:(x.copy.value)) x.tid)
        &: ~:(is_in sending parent))
      |> concat_lsb
    in
    let%hw next_tid = round_robin ready ~last:last_tid.value ~default:(ones 4) in
    let next_pc = of_slot next_tid (fun thread -> thread.pc) in
    (* a copy takes clocks no thread can use, or every other one *)
    let copy_goes = sending &: (turn.value |: no_bits_set ready) in
    let register_goes = host.register &: ~:copy_goes in
    (* threads go first at data memory, but pause once for a host which was held up *)
    let thread_goes =
      any_bit_set ready
      &: ~:(host.imem)
      &: ~:(host.register)
      &: ~:copy_goes
      &: ~:(host_waits.value)
    in
    let imem =
      Mem.Imem.hierarchical
        ~build_mode
        scope
        { port =
            { clk = clocking.clk
            ; enable = host.imem |: thread_goes
            ; write = host.imem
            ; address = mux2 host.imem host.address.:[9, 1] next_pc
            ; data = host.data
            }
        ; high = lsb host.address
        }
    in
    let dies tid = mux tid (bits_lsb family.die) in
    compile
      [ d.valid <-- (copy_goes |: register_goes |: (thread_goes &: ~:(dies next_tid)))
      ; d.host <-- (copy_goes |: register_goes)
      ; d.copy <-- copy_goes
      ; d.register <-- mux2 copy_goes (ue pair.value) (sel_bottom host.address ~width:4)
      ; if_ copy_goes [ d.tid <-- parent.value ]
        @@ elif
             register_goes
             (let tid = mux2 (ue host.id <:. slots) host.id (zero 4) in
              [ d.tid <-- tid; d.pc <-- of_slot tid (fun thread -> thread.pc) ])
        @@ elif
             thread_goes
             [ d.tid <-- next_tid; d.pc <-- next_pc; last_tid <-- next_tid ]
             []
      ];
    (* read registers *)
    let instruction =
      mux2
        d.copy.value
        (copy_instruction ~pair:(sel_bottom d.register.value ~width:3))
        (mux2 d.host.value (host_instruction ~register:d.register.value) imem.q)
    in
    let thread = Thread.O.Of_signal.mux d.tid.value threads in
    let a =
      operand_a
        (Isa.Compute.Of_signal.unpack instruction).source
        ~stage:(Decode.Of_always.value d)
        ~thread
        ~alone:(mux d.tid.value (bits_lsb family.solo))
        ~spawned:spawned.value
        ~pads:pad_in
        ~now:now.value
        ~tape_now:tape.now
    in
    compile
      [ x.valid <-- (d.valid.value &: (d.host.value |: ~:(dies d.tid.value)))
      ; x.host <-- d.host.value
      ; x.copy <-- d.copy.value
      ; when_
          d.valid.value
          [ x.tid <-- d.tid.value
          ; x.pc <-- d.pc.value
          ; x.instruction <-- instruction
          ; x.a <-- a
          ; x.b <-- operand_b instruction ~copy:d.copy.value ~context:thread.context
          ; x.x <-- thread.context.x
          ; x.y <-- thread.context.y
          ; x.reads_io <-- reads_io instruction
          ; x.has_word <-- Isa.Io_state.Of_signal.is thread.context.line.io_state In
          ]
      ];
    (* execute *)
    let { Execute.tid; pc; instruction; a; b; reads_io; has_word; _ } =
      Execute.Of_always.value x
    in
    let burst = Isa.Burst.Of_signal.unpack instruction in
    let compute = Isa.Compute.Of_signal.unpack instruction in
    let branch = Isa.Branch.Of_signal.unpack instruction in
    let system = Isa.System.Of_signal.unpack instruction in
    let is_kind = Isa.Kind.Of_signal.is compute.kind in
    let is_load = is_kind Compute &: Isa.Alu_op.Of_signal.is compute.op Load in
    let is_store = is_kind Compute &: Isa.Alu_op.Of_signal.is compute.op Store in
    let is_dec =
      is_kind Branch
      &: ~:(branch.claim)
      &: Isa.Condition.Of_signal.is branch.condition Dec
    in
    let is_system op = is_kind System &: Isa.System_op.Of_signal.is system.op op in
    let self = Thread.O.Of_signal.mux tid threads in
    let alone = mux tid (bits_lsb family.solo) in
    let io_is = Isa.Io_state.Of_signal.is self.context.line.io_state in
    let queue = sel_bottom system.address ~width:3 in
    let own_page = instruction.:(9) in
    let queues = Queues.create scope spec in
    let has_words = Queues.has_words queues in
    let has_room = Queues.has_room queues in
    (* free slots *)
    let%hw_var spare = reg ~width:5 in
    let%hw_var took = reg ~width:1 in
    let%hw_var freed = reg ~width:1 in
    let copies =
      mux2
        (is_system Fork &: ~:(host.start))
        (sel_bottom system.address ~width:5)
        (of_unsigned_int ~width:5 2)
    in
    let enough_free = ~:(took.value) &: (spare.value >=: copies) in
    (* of all held up forks this one goes first *)
    let%hw_var lead = reg ~width:4 in
    let%hw_var lead_valid = reg ~width:1 in
    let after_others = lead_valid.value &: (lead.value <>: tid) in
    (* blocked or not *)
    let%hw live = x.valid.value &: ~:(x.host.value) &: self.alive in
    let no_word = reads_io &: ~:has_word in
    let writes_io =
      let is_io = Fn.flip Isa.Register.Of_signal.is Io in
      let writes_target =
        is_kind Compute &: ~:is_store |: Util.any_of is_system [ Pull; Jump_and_link ]
      in
      writes_target &: is_io compute.target |: (is_dec &: is_io compute.source)
    in
    let needs_port = is_kind Burst |: Util.any_of is_system [ Fork; Spawn; Sync ] in
    let%hw to_handler = self.port_failed &: (needs_port |: no_word |: writes_io) in
    let runs = needs_port &: self.run in
    let unsent = writes_io &: ~:reads_io &: (io_is Out |: (io_is In &: self.run)) in
    (* effects outside of a thread are held back until no rival is left *)
    let has_rivals =
      ~:alone
      &: (is_store
          &: ~:own_page
          |: Util.any_of is_system [ Push; Pull; Pin; Spawn; Irq; Solo; Tape ])
    in
    let not_live = is_system Pin &: ~:(self.pin_ok) in
    let queue_empty = is_system Pull &: ~:(mux queue has_words) in
    let queue_full = is_system Push &: ~:(mux queue has_room) in
    let no_slot =
      (* a stop would miss new copies, and a start goes before any fork *)
      Util.any_of is_system [ Fork; Spawn ]
      &: (~:enough_free |: busy.value |: host.stop |: host.start |: after_others)
    in
    let%hw blocks =
      ~:to_handler
      &: (runs
          |: no_word
          |: unsent
          |: has_rivals
          |: not_live
          |: queue_empty
          |: queue_full
          |: no_slot)
    in
    let reason =
      (* a fork held up by others runs again at once, so a listener stays busy and misses
         nothing *)
      let soon =
        busy.value
        |: took.value
        |: host.stop
        |: (host.start &: enough_free)
        |: after_others
      in
      let open Thread.Block.Of_signal in
      priority_select_with_default
        [ { valid = runs; value = of_enum Port }
        ; { valid = no_word; value = of_enum Word }
        ; { valid = unsent; value = of_enum Unsent }
        ; { valid = has_rivals |: not_live; value = of_enum Alone }
        ; { valid = queue_empty; value = of_enum Queue_empty }
        ; { valid = queue_full; value = of_enum Queue_full }
        ]
        ~default:(mux2 soon (of_enum Nothing) (of_enum Slot))
    in
    let%hw runs_now = live &: ~:to_handler &: ~:blocks in
    (* few checks hold these up, so a shorter path is enough *)
    let reads = live &: ~:no_word in
    let on_tape = reads &: is_system Tape &: alone in
    let rewinds = on_tape &: lsb system.address in
    let holds = condition ~a ~b branch in
    let after = pc +:. 1 in
    let target = system.address in
    let next_pc =
      mux2 (is_system Jump_register) (sel_bottom a ~width:9 +: target)
      @@ mux2
           (is_kind Branch &: ~:(branch.claim) &: holds |: is_system Jump_and_link)
           target
           after
    in
    let%hw_var polys =
      Variable.reg spec ~width:64 ~reset_to:(Bits.of_hex ~width:64 "0000a001edb88320")
    in
    let wide = instruction.:(5) in
    let alu =
      Alu.hierarchical
        scope
        { fn = Isa.Alu_op.Of_signal.(mux2 is_dec (of_enum Sub) compute.op)
        ; a
        ; b
        ; cx = x.x.value
        ; cy = mux2 wide x.y.value (zero 16)
        ; poly = mux instruction.:(4) (split_lsb polys.value ~part_width:32)
        }
    in
    (* fork, spawn and host start *)
    let forks = runs_now &: is_system Fork in
    let spawns = runs_now &: is_system Spawn in
    let started = host.start &: enough_free &: ~:(busy.value) in
    let fresh = ~:(forks |: spawns) in
    let copy_writes register =
      m.copy.value &: Isa.Register.Of_signal.(is (of_raw m.target.value) register)
    in
    (* whether time passed on each of last 3 clocks *)
    let%hw_var steps = reg ~width:3 in
    (* clocks since a count arrived, which missed 3 on its way *)
    let%hw_var lag = reg ~width:3 in
    (* held up forks take turns, going round from last parent *)
    let%hw_var held = reg ~width:slots in
    compile
      [ if_
          (forks |: spawns)
          [ pair <--. 1; busy <-- vdd; parent <-- tid; spawned <-- spawns ]
          [ pair <-- pair.value +: uextend copy_goes ~width:3
          ; when_ (copy_writes Mode) [ busy <-- gnd ]
          ]
      ; turn <-- ~:copy_goes
      ; (let passes = ~:(of_slot parent.value in_tape_time) |: lsb tape.step.clocks in
         steps <-- lsbs steps.value @: passes)
      ; lag <-- lsbs lag.value @: copy_writes Pins
      ; (let ours =
           mux2 live (sel_bottom (binary_to_onehot tid) ~width:slots) (zero slots)
         in
         let tries_again = blocks &: Thread.Block.Of_signal.is reason Nothing in
         held
         <-- (per_slot (fun thread -> thread.alive)
              &: mux2 tries_again (held.value |: ours) (held.value &: ~:ours)))
      ; lead_valid <-- any_bit_set held.value
      ; lead <-- round_robin held.value ~last:parent.value ~default:(zero 4)
      ; spare <-- family.free +:. 1
      ; took <-- started
      ; freed <-- (family.free >=: spare.value)
      ];
    Family.O.Of_signal.assign
      family
      (Family.hierarchical
         scope
         { alive = per_slot (fun thread -> thread.alive |: thread.fill)
         ; roots = List.map threads ~f:(fun thread -> thread.root)
         ; refute = per_slot (fun thread -> thread.refute)
         ; cut = reads &: is_system Cut
         ; cut_id = tid
         ; stop = repeat host.stop ~count:slots &: sel_bottom host.data ~width:slots
         ; copies
         });
    (* data memory *)
    let pushes = runs_now &: is_system Push in
    let pulls = runs_now &: is_system Pull in
    let uses_memory = runs_now &: (is_load |: is_store) |: pushes |: pulls in
    let host_tape = msb host.address &: (host.read |: host.write) in
    let host_memory =
      ~:host_tape &: (host.read |: host.write |: host.push |: host.pull)
    in
    let host_goes = host_memory &: ~:uses_memory in
    let host_queue = sel_bottom host.id ~width:3 in
    let host_pushes = host_goes &: host.push &: mux host_queue has_room in
    let host_pulls = host_goes &: host.pull &: mux host_queue has_words in
    let queue_now =
      { Thread.Queue_event.pushed = pushes |: host_pushes
      ; pulled = pulls |: host_pulls
      ; queue = mux2 uses_memory queue host_queue
      }
    in
    let queue_address =
      Queues.address queues ~queue:queue_now.queue ~push:queue_now.pushed
    in
    let thread_address =
      let sum = sel_bottom b ~width:9 +: sel_bottom compute.number ~width:9 in
      mux2 (Util.any_of is_system [ Push; Pull ]) queue_address
      @@ mux2 own_page (concat_msb [ vdd; tid; sel_bottom sum ~width:4 ]) sum
    in
    let host_address = mux2 (host.push |: host.pull) queue_address (lsbs host.address) in
    let dmem =
      Mem.Dmem.hierarchical
        ~build_mode
        scope
        { clk = clocking.clk
        ; enable = uses_memory |: host_goes
        ; write = mux2 uses_memory (is_store |: is_system Push) (host.write |: host_pushes)
        ; address = mux2 uses_memory thread_address host_address
        ; data = mux2 uses_memory a host.data
        }
    in
    let%hw.Thread.Queue_event.Of_always queue_event =
      Thread.Queue_event.Of_always.reg spec
    in
    compile
      [ now <-- now.value +:. 1
      ; host_waits <-- (host_memory &: uses_memory)
      ; Thread.Queue_event.Of_always.assign queue_event queue_now
      ; Queues.advance queues queue_now
      ; polys
        <-- (split_lsb polys.value ~part_width:16
             |> List.mapi ~f:(fun half old ->
               let is_ours = sel_bottom host.address ~width:2 ==:. half in
               mux2 (host.poly &: is_ours) host.data old)
             |> concat_lsb)
      ; if_ (runs_now &: is_system Irq) [ irq <-- vdd ]
        @@ elif host.clear_irq [ irq <-- gnd ] []
      ];
    (* tape *)
    let pin =
      concat_msb
        [ tape.levels; wires.level.:[19, 16] |: ~:(wires.drive.:[19, 16]); pad_in ]
    in
    Tape.O.Of_signal.assign
      tape
      (Tape.hierarchical
         ~build_mode
         scope
         { clocking
         ; pin = sel_bottom pin ~width:20
         ; mark = on_tape &: ~:(lsb system.address)
         ; heard = in_tape_time self
         ; group = system.address.:[2, 1]
         ; back = rewinds &: tape.marked
         ; speed = system.address.:[3, 1]
         ; hold = any_bit_set (per_slot (fun thread -> thread.hold))
         ; looked = self.seen |: self.run
         ; host =
             { request = host_tape
             ; write = host.write
             ; address = lsbs host.address
             ; data = host.data
             }
         });
    (* write back *)
    compile
      [ m.valid
        <-- (x.copy.value
             |: (runs_now
                 &: (is_kind Compute
                     &: ~:is_store
                     |: is_dec
                     |: Util.any_of is_system [ Pull; Jump_and_link; Fork ])))
      ; m.y_valid
        <-- (runs_now
             &: is_kind Compute
             &: Isa.Alu_op.Of_signal.is compute.op Crc
             &: wide
             |: (x.copy.value &: (queue ==:. 2)))
      ; m.loads <-- (is_load |: is_system Pull)
      ; m.host <-- (x.valid.value &: x.host.value &: ~:(x.copy.value))
      ; m.copy <-- x.copy.value
      ; m.over <-- (io_is In &: ~:reads_io)
      ; when_
          x.valid.value
          [ m.tid <-- tid
          ; m.target
            <-- mux2 (is_system Fork) (zero 4)
                @@ Isa.Register.to_raw
                     (Isa.Register.Of_signal.mux2 is_dec compute.source compute.target)
          ; m.result
            <-- mux2 (is_system Fork) (zero 16)
                @@ mux2 (is_system Jump_and_link) (uextend after ~width:16) alu.r
          ; m.y <-- mux2 x.copy.value a alu.ry
          ]
      ];
    (* host answers *)
    let%hw_var memory_read = reg ~width:1 in
    let%hw_var tape_read = reg ~width:1 in
    let%hw_var done_ = reg ~width:1 in
    let%hw_var valid = reg ~width:1 in
    let%hw_var data = reg ~width:16 in
    compile
      [ memory_read <-- (host_goes &: (host.read |: host.pull))
      ; tape_read <-- (tape.ack &: host.read)
      ; done_ <-- (memory_read.value |: tape_read.value |: m.host.value)
      ; when_ host_goes [ valid <-- (~:(host.pull) |: mux host_queue has_words) ]
      ; when_ (tape.ack |: m.host.value) [ valid <-- vdd ]
      ; when_ memory_read.value [ data <-- dmem.q ]
      ; when_ tape_read.value [ data <-- tape.q ]
      ; when_ m.host.value [ data <-- m.result.value ]
      ];
    (* threads *)
    List.iteri threads ~f:(fun slot thread ->
      let ours tid = tid ==:. slot in
      (* all copies fill at once *)
      let is_target = mux2 m.copy.value thread.fill (ours m.tid.value) in
      Thread.O.Of_signal.assign
        thread
        (Thread.hierarchical
           ~id:slot
           scope
           { clocking
           ; pin
           ; step = tape.step
           ; rewind = rewinds &: tape.marked
           ; act = family.solo.:(slot) &: (~:(in_tape_time thread) |: tape.live)
           ; load =
               { valid = family.chosen.:(slot) &: (forks |: spawns |: started)
               ; fresh
               ; number = repeat ~:fresh ~count:4 &: List.nth_exn family.number slot
               ; root = mux2 forks self.root family.new_root
               ; pc =
                   mux2 fresh (sel_bottom host.data ~width:9) @@ mux2 forks after target
               ; tape = ~:fresh &: in_tape_time self
               ; seen = self.seen
               }
           ; fill_lag = msb steps.value &: any_bit_set lag.value
           ; execute =
               { valid = live &: ours tid
               ; blocks
               ; reason
               ; detail = mux2 (has_rivals |: not_live) (uextend not_live ~width:3) queue
               ; next_pc
               ; to_handler = live &: to_handler
               ; starts = live &: is_kind Burst &: ~:(self.port_failed) &: ~:(self.run)
               ; burst
               ; takes_io = runs_now &: reads_io
               ; idle = reads &: is_system Idle
               ; halt = reads &: is_system Halt
               ; claim_fails =
                   reads
                   &: is_kind Branch
                   &: branch.claim
                   &: ~:holds
                   |: (rewinds &: ~:(tape.marked))
               }
           ; write_back =
               { valid = m.valid.value &: is_target
               ; target = Isa.Register.Of_signal.of_raw m.target.value
               ; data = mux2 m.loads.value dmem.q m.result.value
               ; over = m.over.value
               ; y_valid = m.y_valid.value &: is_target
               ; y = m.y.value
               }
           ; die = family.die.:(slot)
           ; solo = family.solo.:(slot)
           ; queue = Thread.Queue_event.Of_always.value queue_event
           ; freed = freed.value
           }));
    Wires.O.Of_signal.assign
      wires
      (Wires.hierarchical
         scope
         { clocking
         ; data = List.map threads ~f:(fun thread -> thread.data)
         ; clock = List.map threads ~f:(fun thread -> thread.clock)
         ; pin =
             (let code = Isa.Clock_action.Of_signal.of_raw system.address.:[6, 5] in
              let code_is = Isa.Clock_action.Of_signal.is code in
              { valid = runs_now &: is_system Pin
              ; level = ~:(code_is Low)
              ; drive = ~:(code_is Release)
              ; index = sel_bottom system.address ~width:5
              })
         });
    { level = wires.level
    ; drive = wires.drive
    ; answer =
        { ack =
            host.imem |: host_goes |: tape.ack |: host.stop |: register_goes |: host.poly
        ; started
        ; done_ = done_.value
        ; valid = valid.value
        ; data = data.value
        }
    ; status =
        (let alive = per_slot (fun thread -> thread.alive) in
         let late = per_slot (fun thread -> thread.late) in
         { alive = uextend alive ~width:16
         ; solo = uextend (alive &: family.solo) ~width:16
         ; late = uextend late ~width:16
         ; words = concat_lsb has_words
         ; room = concat_lsb has_room
         ; tape = concat_msb [ tape.lost; tape.live; tape.marked; tape.head ]
         ; irq = irq.value
         })
    }
  ;;

  let hierarchical ~build_mode scope =
    let module Scoped = Hierarchy.In_scope (I) (O) in
    (* a path out of one module and into another one counts as a loop here, and a flat
       build finds any real one *)
    let config = { Circuit.Config.default with detect_combinational_loops = false } in
    Scoped.hierarchical ~config ~scope ~name:"core" (create ~build_mode)
  ;;
end
