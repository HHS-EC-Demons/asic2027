open! Core

module type S = sig
  (** Threads at once, up to 16. *)
  val slots : int
end

(** As we send our chip to a foundry. *)
module Ours = struct
  let slots = 14
end
