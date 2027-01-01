`default_nettype none
`timescale 1ns / 1ps

/* This testbench just instantiates the module and makes some convenient wires
   that can be driven / tested by the cocotb test.py.
*/
module tb ();

  // Dump the signals to a FST file. You can view it with gtkwave or surfer.
  initial begin
    if ($test$plusargs("wave")) begin
      $dumpfile("tb.fst");
      $dumpvars(0, tb);
    end
    #1;
  end

`ifdef DELAYS
  // each gate and wire takes as long as in our layout
  initial $sdf_annotate("delays.sdf", user_project);
`endif

  // Wire up the inputs and outputs:
  reg clk;
  reg rst_n;
  reg ena;
  reg [7:0] ui_in;
  reg [7:0] uio_in;
  wire [7:0] uo_out;
  wire [7:0] uio_out;
  wire [7:0] uio_oe;

  // levels at pins of our chip
  wire [7:0] ui, uio;
`ifdef EDGES
  late moved[15:0] (
      .in ({ui_in, uio_in}),
      .out({ui, uio})
  );
`else
  assign {ui, uio} = {ui_in, uio_in};
`endif

  tt_um_hhs_asic2027 user_project (
      .ui_in  (ui),       // Dedicated inputs
      .uo_out (uo_out),   // Dedicated outputs
      .uio_in (uio),      // IOs: Input path
      .uio_out(uio_out),  // IOs: Output path
      .uio_oe (uio_oe),   // IOs: Enable path (active high: 0=input, 1=output)
      .ena    (ena),      // enable - goes high when design is selected
      .clk    (clk),      // clock
      .rst_n  (rst_n)     // not reset
  );

`ifdef PACE
  watch watch ();
`endif

  // levels on every pad, for referee.py
  wire [7:0] io = (uio_out & uio_oe) | (uio_in & ~uio_oe);
  pads pads (
      .ui(ui_in),
      .uo(uo_out),
      .io(io)
  );

endmodule

module pads (
    input wire [7:0] ui,
    input wire [7:0] uo,
    input wire [7:0] io
);
  reg [2047:0] file;
  initial
    if ($value$plusargs("pads=%s", file)) begin
      $dumpfile(file);
      $dumpvars(1, pads);
    end
endmodule

`ifdef EDGES
// each edge comes up to EDGES ps late by an amount of its own, so two wires which change at once do so apart
module late (
    input  wire in,
    output reg  out
);
  real at, due = 0;
  always @(in) begin
    at = $realtime + $urandom_range(`EDGES) / 1000.0;
    if (at <= due) at = due + 0.001;  // edges of one wire stay in order
    due = at;
    out <= #(at - $realtime) in;
  end
endmodule
`endif
