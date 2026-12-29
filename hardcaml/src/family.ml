open! Core
open! Hardcaml
open! Signal

module Make (Config : Config.S) = struct
  open Config

  module I = struct
    type 'a t =
      { alive : 'a [@bits slots]
      ; roots : 'a list [@bits 4] [@length slots]
      ; refute : 'a [@bits slots]
      ; cut : 'a
      ; cut_id : 'a [@bits 4]
      ; stop : 'a [@bits slots]
      ; copies : 'a [@bits 5]
      }
    [@@deriving hardcaml]
  end

  module O = struct
    type 'a t =
      { die : 'a [@bits slots]
      ; solo : 'a [@bits slots]
      ; new_root : 'a [@bits 4]
      ; free : 'a [@bits 5]
      ; chosen : 'a [@bits slots]
      ; number : 'a list [@bits 4] [@length slots]
      }
    [@@deriving hardcaml]
  end

  let per_slot f = List.init slots ~f |> concat_lsb

  (* adds in halves to stay fast *)
  let rec running_sums = function
    | [] | [ _ ] as done_ -> done_
    | counts ->
      let #(low, high) =
        List.split_n counts (Int.floor_pow2 (List.length counts - 1))
      in
      let low = running_sums low in
      low @ List.map (running_sums high) ~f:(( +: ) (List.last_exn low))
  ;;

  let create
    (_ : Scope.t)
    ({ alive; roots; refute; cut; cut_id; stop; copies } : _ I.t)
    : _ O.t
    =
    let others slot = List.init slots ~f:Fn.id |> List.filter ~f:(( <> ) slot) in
    let is_rival =
      (* each pair shares one comparator *)
      let roots = Array.of_list roots in
      let related =
        Array.init slots ~f:(fun a -> Array.init a ~f:(fun b -> roots.(a) ==: roots.(b)))
      in
      fun slot ~of_ -> related.(Int.max slot of_).(Int.min slot of_) &: alive.:(slot)
    in
    let any_rival ~of_ ~f =
      List.map (others of_) ~f:(fun slot -> is_rival slot ~of_ &: f slot)
      |> reduce ~f:( |: )
    in
    let solo = per_slot (fun slot -> ~:(any_rival ~of_:slot ~f:(fun _ -> vdd))) in
    let die =
      per_slot (fun slot ->
        let stands rival = ~:(refute.:(rival)) in
        (* if every copy fails on one clock, lowest slot stays to run its handler *)
        let outlives rival = if rival < slot then vdd else stands rival in
        let cuts rival = cut &: (cut_id ==:. rival) &: stands rival in
        alive.:(slot)
        &: ((refute.:(slot) &: any_rival ~of_:slot ~f:outlives)
            |: any_rival ~of_:slot ~f:cuts
            |: stop.:(slot)))
    in
    let new_root =
      let used =
        List.map2_exn (bits_lsb alive) roots ~f:(fun alive root ->
          mux2 alive (binary_to_onehot root) (zero 16))
        |> reduce ~f:( |: )
      in
      priority_select_with_default
        (List.init slots ~f:(fun root ->
           { With_valid.valid = ~:(used.:(root))
           ; value = of_unsigned_int ~width:4 root
           }))
        ~default:(zero 4)
    in
    let free_so_far =
      running_sums (List.map (bits_lsb ~:alive) ~f:(uextend ~width:5))
    in
    { die
    ; solo
    ; new_root
    ; free = List.last_exn free_so_far
    ; chosen = ~:alive &: concat_lsb (List.map free_so_far ~f:(fun count -> count <: copies))
    ; number = List.map free_so_far ~f:(sel_bottom ~width:4)
    }
  ;;

  let hierarchical scope =
    let module Scoped = Hierarchy.In_scope (I) (O) in
    Scoped.hierarchical ~scope ~name:"family" create
  ;;
end
