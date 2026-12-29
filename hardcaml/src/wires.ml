open! Core
open! Hardcaml
open! Signal

let count = 24
let exists wire = wire < 14 || (wire >= 16 && wire < 20)

module Write = struct
  type 'a t =
    { valid : 'a
    ; level : 'a
    ; drive : 'a
    ; index : 'a [@bits 5]
    }
  [@@deriving hardcaml]
end

module Make (Config : Config.S) = struct
  module I = struct
    type 'a t =
      { clocking : 'a Async_clocking.t
      ; data : 'a Write.t list [@length Config.slots]
      ; clock : 'a Write.t list [@length Config.slots]
      ; pin : 'a Write.t
      }
    [@@deriving hardcaml]
  end

  module O = struct
    type 'a t =
      { level : 'a [@bits count]
      ; drive : 'a [@bits count]
      }
    [@@deriving hardcaml]
  end

  let create scope ({ clocking; data; clock; pin } : _ I.t) : _ O.t =
    let spec = Async_clocking.to_spec clocking in
    let existing = List.init count ~f:(fun wire -> of_bool (exists wire)) |> concat_lsb in
    (* wires some write names while [f] holds for that write *)
    let named_by f =
      List.concat [ data; clock; [ pin ] ]
      |> List.map ~f:(fun (write : _ Write.t) ->
        let wires = sel_bottom (binary_to_onehot write.index) ~width:count in
        repeat (write.valid &: f write) ~count &: wires)
      |> reduce ~f:( |: )
      |> ( &: ) existing
    in
    let written = named_by (fun _ -> vdd) in
    (* last write wins, writes on one clock combine *)
    let register f ~reset_to =
      let raised = named_by f in
      reg_fb spec ~reset_to ~width:count ~f:(fun now -> (now &: ~:written) |: raised)
    in
    let%hw level = register (fun write -> write.level) ~reset_to:(Bits.ones count) in
    let%hw drive = register (fun write -> write.drive) ~reset_to:(Bits.zero count) in
    { level; drive }
  ;;

  let hierarchical scope =
    let module Scoped = Hierarchy.In_scope (I) (O) in
    Scoped.hierarchical ~scope ~name:"wires" create
  ;;
end
