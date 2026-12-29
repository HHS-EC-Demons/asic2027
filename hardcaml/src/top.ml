open! Core
open! Hardcaml
open! Signal

let name = "tt_um_hhs_asic2027"

module I = struct
  type 'a t =
    { ui_in : 'a [@bits 8]
    ; uio_in : 'a [@bits 8]
    ; ena : 'a
    ; clk : 'a
    ; rst_n : 'a
    }
  [@@deriving hardcaml]
end

module O = struct
  type 'a t =
    { uo_out : 'a [@bits 8]
    ; uio_out : 'a [@bits 8]
    ; uio_oe : 'a [@bits 8]
    }
  [@@deriving hardcaml]
end

module Make (Config : Config.S) = struct
  module Chip_core = Chip_core.Make (Config)

  let create ~build_mode scope ({ ui_in; uio_in; ena = _; clk; rst_n } : _ I.t) : _ O.t =
    (* reset ends on a clock edge *)
    let%hw reset_done =
      reg_fb
        (Async_clocking.to_spec { clk; rst_n })
        ~width:2
        ~f:(fun passed -> lsb passed @: vdd)
    in
    let clocking = { Async_clocking.clk; rst_n = msb reset_done } in
    (* outside levels come from other clocks, so two flops settle each one *)
    let settle = reg (Async_clocking.to_spec clocking) ~reset_to:(Bits.ones 16) in
    let%hw pads = settle (ui_in @: uio_in) in
    let%hw settled = settle pads in
    let core = Chip_core.O.Of_signal.wires () in
    let host =
      Host.hierarchical
        scope
        { clocking
        ; sck = ui_in.:(7)
        ; mosi = ui_in.:(6)
        ; cs_n = ui_in.:(5)
        ; answer = core.answer
        ; status = core.status
        }
    in
    Chip_core.O.Of_signal.assign
      core
      (Chip_core.hierarchical
         ~build_mode
         scope
         { clocking; pad_in = settled; request = host.request });
    { uo_out =
        (* a released output reads high, like a pulled up wire *)
        concat_msb
          [ host.miso; core.status.irq; core.level.:[13, 8] |: ~:(core.drive.:[13, 8]) ]
    ; uio_out = core.level.:[7, 0]
    ; uio_oe = core.drive.:[7, 0]
    }
  ;;
end
