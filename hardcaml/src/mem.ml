open! Core
open! Hardcaml
open! Signal

module Port = struct
  type 'a t =
    { clk : 'a
    ; enable : 'a
    ; write : 'a
    ; address : 'a [@bits 9]
    ; data : 'a [@bits 16]
    }
  [@@deriving hardcaml]
end

let macro ~halves ({ clk; enable; write; address; data } : _ Port.t) =
  let count = List.length halves in
  let width = 16 * count in
  let ram =
    Instantiation.create
      ()
      ~name:[%string "RM_IHPSG13_1P_512x%{width#Int}_c2_bm_bist"]
      ~instance:"ram"
      ~inputs:
        [ "A_CLK", clk
        ; "A_MEN", enable
        ; "A_WEN", write
        ; "A_REN", ~:write
        ; "A_ADDR", address
        ; "A_DIN", repeat data ~count
        ; "A_BM", List.map halves ~f:(repeat ~count:16) |> concat_lsb
        ; "A_DLY", vdd
        ; "A_BIST_CLK", gnd
        ; "A_BIST_EN", gnd
        ; "A_BIST_MEN", gnd
        ; "A_BIST_WEN", gnd
        ; "A_BIST_REN", gnd
        ; "A_BIST_ADDR", zero 9
        ; "A_BIST_DIN", zero width
        ; "A_BIST_BM", zero width
        ]
      ~outputs:[ "A_DOUT", width ]
  in
  Instantiation.output ram "A_DOUT"
;;

(* a word read stays until a next read *)
let model ~halves ({ clk; enable; write; address; data } : _ Port.t) =
  List.map halves ~f:(fun half ->
    Ram.create
      ~collision_mode:Read_before_write
      ~size:512
      ~write_ports:
        [| { write_clock = clk
           ; write_address = address
           ; write_enable = enable &: write &: half
           ; write_data = data
           }
        |]
      ~read_ports:
        [| { read_clock = clk
           ; read_address = address
           ; read_enable = enable &: ~:write
           }
        |]
      ()
    |> Array.to_list
    |> concat_lsb)
  |> concat_lsb
;;

let ram ~(build_mode : Build_mode.t) =
  match build_mode with
  | Synthesis -> macro
  | Simulation -> model
;;

module Imem = struct
  module I = struct
    type 'a t =
      { port : 'a Port.t [@rtlmangle false]
      ; high : 'a
      }
    [@@deriving hardcaml]
  end

  module O = struct
    type 'a t = { q : 'a [@bits 32] } [@@deriving hardcaml]
  end

  let create ~build_mode (_ : Scope.t) ({ port; high } : _ I.t) : _ O.t =
    { q = ram ~build_mode ~halves:[ ~:high; high ] port }
  ;;

  let hierarchical ~build_mode scope =
    let module Scoped = Hierarchy.In_scope (I) (O) in
    Scoped.hierarchical ~scope ~name:"imem" (create ~build_mode)
  ;;
end

module Dmem = struct
  module I = Port

  module O = struct
    type 'a t = { q : 'a [@bits 16] } [@@deriving hardcaml]
  end

  let create ~build_mode (_ : Scope.t) (port : _ I.t) : _ O.t =
    { q = ram ~build_mode ~halves:[ vdd ] port }
  ;;

  let hierarchical ~build_mode ?instance scope =
    let module Scoped = Hierarchy.In_scope (I) (O) in
    Scoped.hierarchical ~scope ?instance ~name:"dmem" (create ~build_mode)
  ;;
end
