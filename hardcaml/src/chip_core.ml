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
