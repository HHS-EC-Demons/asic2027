open! Core
open! Hardcaml
open! Asic2027

let generate () =
  let module C = Circuit.With_interface (Alu.I) (Alu.O) in
  let scope = Scope.create () in
  let circuit = C.create_exn ~name:"top" (Alu.hierarchical scope) in
  Rtl.create ~database:(Scope.circuit_database scope) Verilog [ circuit ]
  |> Rtl.full_hierarchy
  |> Rope.to_string
  |> print_endline
;;

let () =
  Command_unix.run
    (Command.basic
       ~summary:"Write our chip as Verilog"
       (let%map_open.Command () = return () in
        generate))
;;
