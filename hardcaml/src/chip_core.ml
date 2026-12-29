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
