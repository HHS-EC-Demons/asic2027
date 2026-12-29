(** Our chip with pads as Tiny Tapeout names them. *)

open! Core
open! Hardcaml

(** Of its module in Verilog. *)
val name : string

module I : sig
  type 'a t =
    { ui_in : 'a (** bits 7 to 5 are sck, data and select of our host port *)
    ; uio_in : 'a
    ; ena : 'a (** always high *)
    ; clk : 'a
    ; rst_n : 'a
    }
  [@@deriving hardcaml]
end

module O : sig
  type 'a t =
    { uo_out : 'a (** bits 7 and 6 are data and irq of our host port *)
    ; uio_out : 'a
    ; uio_oe : 'a
    }
  [@@deriving hardcaml]
end

module Make (_ : Config.S) : sig
  val create : build_mode:Build_mode.t -> Scope.t -> Interface.Create_fn(I)(O).t
end
