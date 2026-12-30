// what each part of our board is and does, in words anybody knows
export const THINGS = {
  chip: ["Our chip", "Finds out which language a device uses"],
  pad: ["Drawing pad", "Sends a drawing to our chip over four wires"],
  screen: ["Screen", "Shows which number our chip read"],
  lamp: ["Light", "14 helpers work in our chip, one light for each"],
  memory: ["Memory chip", "Keeps programs while power is off"],
  usb: ["USB chip", "Passes programs from a computer to our chip"],
  display: ["Screen chip", "Turns each dot of our screen on or off"],
  touch: ["Touch chip", "Finds where a finger draws on our pad"],
  power: ["Power chip", "Turns cable power into what our chip needs"],
  guard: ["Guard chip", "Keeps static shocks away from our chip"],
  crystal: ["Crystal", "Ticks 60 million times a second for our chip"],
  coil: ["Coil", "Smooths power for our chip"],
  can: ["Large capacitor", "Stores power for busy moments"],
  capacitor: ["Capacitor", "Keeps power steady for a chip nearby"],
  resistor: ["Resistor", "Limits how much electricity flows"],
  pins: ["Pins", "Cables to other devices plug in here"],
  hole: ["Screw hole", "Holds our board in a case"],
  inputs: ["Four wires", "Carry a drawing to our chip"],
  outputs: ["Four wires", "Carry an answer to our screen"],
  lines: ["Thin wires", "Each one switches one light"],
  board: ["Green board", "We drew this board, but our chip's design is real"],
};

// inside our chip
export const INSIDE = {
  helpers: ["14 helpers", "All work at once, and each one tries another guess"],
  program: ["Program memory", "Holds 512 steps, so each helper knows what to do"],
  data: ["Data memory", "Holds 512 numbers for 14 helpers"],
  tape: ["Tape", "Records four wires, so a message can play again"],
  bonds: ["Gold wires", "Join legs and chip, each thinner than a hair"],
  legs: ["Legs", "64 legs carry power and messages in and out"],
  die: ["Real chip inside", "Our own design with half a million tiny switches"],
  helper: ["Helper", "14 helpers work at once, and this is one"],
};

// these have their names up in our open chip, once around our die
export const NAMED = ["bonds", "helpers", "tape", "data", "program", "legs"];

// one of each kind, our chip and all it holds first, our next button goes through all of these
export const KINDS = ["chip", ...Object.keys(INSIDE), ...Object.keys(THINGS).slice(1)];
