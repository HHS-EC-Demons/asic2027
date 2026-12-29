open! Core
open! Hardcaml
open! Hardcaml_waveterm
open! Asic2027

module Chip = Top.Make (struct
    let slots = 2
  end)

module I = struct
  type 'a t =
    { clocking : 'a Async_clocking.t
    ; sck : 'a
    ; mosi : 'a
    ; cs_n : 'a
    ; ui0 : 'a
    }
  [@@deriving hardcaml]
end

module O = struct
  type 'a t = { uo0 : 'a } [@@deriving hardcaml]
end

let create scope ({ clocking = { clk; rst_n }; sck; mosi; cs_n; ui0 } : _ I.t) : _ O.t =
  let open Signal in
  let chip =
    Chip.create
      ~build_mode:Simulation
      scope
      { ui_in = concat_msb [ sck; mosi; cs_n; ones 4; ui0 ]
      ; uio_in = ones 8
      ; ena = vdd
      ; clk
      ; rst_n
      }
  in
  { uo0 = lsb chip.uo_out }
;;

module Harness = Hardcaml_test_harness.Cyclesim_harness.Make (I) (O)
open Bits

(* high bit first, and 8 clocks for each bit *)
let send_frame sim frame =
  let { I.sck; mosi; cs_n; _ } = Cyclesim.inputs sim in
  cs_n := gnd;
  List.iter (bits_msb frame) ~f:(fun bit ->
    mosi := bit;
    Cyclesim.cycle sim ~n:4;
    sck := vdd;
    Cyclesim.cycle sim ~n:4;
    sck := gnd);
  Cyclesim.cycle sim ~n:4;
  cs_n := vdd;
  Cyclesim.cycle sim ~n:4
;;

let write_program sim words =
  let halves =
    List.concat_map words ~f:(fun word ->
      split_lsb (of_hex ~width:32 word) ~part_width:16)
  in
  send_frame sim (concat_msb (of_hex ~width:24 "100000" :: halves))
;;

let start sim = send_frame sim (of_hex ~width:24 "600000")

let push sim ~queue word =
  send_frame
    sim
    (concat_msb
       [ of_hex ~width:4 "4"
       ; of_unsigned_int ~width:4 queue
       ; of_unsigned_int ~width:16 word
       ])
;;

let wait_for sim register =
  let register = Cyclesim.lookup_reg_by_name sim register |> Option.value_exn in
  while Cyclesim.Reg.equal_bits register gnd do
    Cyclesim.cycle sim
  done
;;

let clocks_after_reset = 4

let print ~signals ~from:(name, level) ~clocks ~clocks_per_character waves =
  let first =
    Waveform.look_for_nth_instance_of_condition_in_waveform
      waves
      ~pos:clocks_after_reset
      ~n:1
      ~conditions:[ { how_to_find = Suffix name; condition = Bits.equal level } ]
    |> Option.value_exn
  in
  let renamed =
    Array.filter_map
      (Wave_data.to_mutable_events waves)
      ~f:(fun (wave : _ Wave_data.Wave.t) ->
        List.Assoc.find signals wave.name ~equal:String.equal
        |> Option.map ~f:(fun name -> { wave with name }))
  in
  let signals_width =
    List.map signals ~f:(fun (_, name) -> String.length name)
    |> List.reduce_exn ~f:Int.max
  in
  (* a clock takes 4 characters, or many clocks share one *)
  let wave_scale, width =
    match clocks_per_character with
    | None -> 1, 4 * clocks
    | Some n -> 1 - (2 * n), clocks / n
  in
  Waveform.print
    (By_mutable_event renamed)
    ~display_rules:
      (List.map signals ~f:(fun (_, name) ->
         Display_rule.port_name_is name ~wave_format:Bit))
    ~signals_width:(signals_width + 2)
    ~display_width:(signals_width + 4 + width)
    ~wave_scale
    ~start_time:(2 * (first - 3))
;;

let run ~program ~signals ~from ~clocks ?clocks_per_character test =
  Harness.run_advanced
    ~create
    ~trace:`All_named
    ~timeout:20_000
    ~print_waves_after_test:(print ~signals ~from ~clocks ~clocks_per_character)
    (fun sim ->
       let { I.clocking; cs_n; ui0; _ } = Cyclesim.inputs sim in
       cs_n := vdd;
       ui0 := vdd;
       Cyclesim.reset sim;
       clocking.rst_n := vdd;
       Cyclesim.cycle sim ~n:clocks_after_reset;
       write_program sim program;
       start sim;
       test sim)
;;
