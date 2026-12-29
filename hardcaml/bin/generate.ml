open! Core
open! Hardcaml
open! Asic2027

let verilog ~slots =
  let module Chip =
    Top.Make (struct
      let slots = slots
    end)
  in
  let module Chip_circuit = Circuit.With_interface (Top.I) (Top.O) in
  let scope = Scope.create () in
  let circuit =
    Chip_circuit.create_exn
      ~config:{ Circuit.Config.default with detect_combinational_loops = false }
      ~name:Top.name
      (Chip.create ~build_mode:Synthesis scope)
  in
  Rtl.create ~database:(Scope.circuit_database scope) Verilog [ circuit ]
  |> Rtl.full_hierarchy
  |> Rope.to_string
;;

let command =
  Command.basic
    ~summary:"Write our chip as Verilog"
    (let%map_open.Command slots =
       flag
         "-slots"
         (optional_with_default Config.Ours.slots int)
         ~doc:"COUNT threads at once, up to 16"
     in
     fun () -> print_endline (verilog ~slots))
;;

let () = Command_unix.run command
