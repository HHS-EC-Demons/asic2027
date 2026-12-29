open! Core
open! Hardcaml
open! Signal

let any_of is cases = List.map cases ~f:is |> reduce ~f:( |: )
