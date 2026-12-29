open! Core
open! Hardcaml

(** High while one of these cases holds. *)
val any_of : ('a -> Signal.t) -> 'a list -> Signal.t
