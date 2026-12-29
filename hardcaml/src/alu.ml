open! Core
open! Hardcaml
open! Signal

module I = struct
  type 'a t =
    { fn : 'a Isa.Alu_op.t
    ; a : 'a [@bits 16]
    ; b : 'a [@bits 16]
    ; cx : 'a [@bits 16]
    ; cy : 'a [@bits 16]
    ; poly : 'a [@bits 32]
    }
  [@@deriving hardcaml]
end

module O = struct
  type 'a t =
    { r : 'a [@bits 16]
    ; ry : 'a [@bits 16]
    }
  [@@deriving hardcaml]
end

let crc_step ~poly crc bit =
  srl crc ~by:1 ^: (poly &: repeat (lsb crc ^: bit) ~count:(width poly))
;;

let create (_ : Scope.t) ({ fn; a; b; cx; cy; poly } : _ I.t) : _ O.t =
  let shift x ~f = log_shift ~f x ~by:b.:[3, 0] in
  let crc =
    let step = crc_step ~poly in
    let after_one = step (cy @: cx) (lsb a) in
    let after_eight = List.fold (bits_lsb a.:[7, 1]) ~init:after_one ~f:step in
    mux2 b.:(3) after_eight after_one
  in
  let r =
    Isa.Alu_op.Of_signal.match_
      fn
      [ Move, b
      ; Add, a +: b
      ; Sub, a -: b
      ; And, a &: b
      ; Or, a |: b
      ; Xor, a ^: b
      ; Shift_left, shift a ~f:sll
      ; Shift_right, shift a ~f:srl
      ; Reverse, shift (reverse a) ~f:srl
      ; Parity, uresize (reduce (bits_lsb (a &: b)) ~f:( ^: )) ~width:16
      ; Crc, sel_bottom crc ~width:16
      ; Load, b
      ; Store, b
      ]
  in
  { r; ry = sel_top crc ~width:16 }
;;

let hierarchical scope =
  let module Scoped = Hierarchy.In_scope (I) (O) in
  Scoped.hierarchical ~scope ~name:"alu" create
;;
