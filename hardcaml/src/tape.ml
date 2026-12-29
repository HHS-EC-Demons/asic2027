open! Core
open! Hardcaml
open! Signal

module Step = struct
  type 'a t =
    { clocks : 'a [@bits 8]
    ; moves : 'a
    ; before : 'a [@bits 4]
    ; wide : 'a
    ; other : 'a
    }
  [@@deriving hardcaml]
end

module Access = struct
  type 'a t =
    { request : 'a
    ; write : 'a
    ; address : 'a [@bits 9]
    ; data : 'a [@bits 16]
    }
  [@@deriving hardcaml]
end

module I = struct
  type 'a t =
    { clocking : 'a Async_clocking.t
    ; pin : 'a [@bits 20]
    ; mark : 'a
    ; heard : 'a
    ; group : 'a [@bits 2]
    ; back : 'a
    ; speed : 'a [@bits 3]
    ; hold : 'a
    ; looked : 'a
    ; host : 'a Access.t
    }
  [@@deriving hardcaml]
end

module O = struct
  type 'a t =
    { now : 'a [@bits 16]
    ; levels : 'a [@bits 4]
    ; step : 'a Step.t
    ; live : 'a
    ; marked : 'a
    ; lost : 'a
    ; head : 'a [@bits 9]
    ; ack : 'a
    ; q : 'a [@bits 16]
    }
  [@@deriving hardcaml]
end

(* one word of tape *)
module Change = struct
  type 'a t =
    { clocks : 'a [@bits 11] (* since a change before *)
    ; coarse : 'a (* counted in steps of 64 *)
    ; levels : 'a [@bits 4]
    }
  [@@deriving hardcaml]

  let clocks { clocks; coarse; levels = _ } =
    mux2 coarse (clocks @: zero 6) (uextend clocks ~width:17)
  ;;

  (* long waits lose detail *)
  let create ~clocks ~levels =
    let coarse = any_bit_set clocks.:[16, 11] in
    { clocks = mux2 coarse clocks.:[16, 6] clocks.:[10, 0]; coarse; levels }
  ;;
end

module Moment = struct
  type 'a t =
    { word : 'a [@bits 9] (* next change to come *)
    ; clocks : 'a [@bits 17] (* since last one *)
    ; levels : 'a [@bits 4]
    ; before : 'a [@bits 4]
    }
  [@@deriving hardcaml]
end
