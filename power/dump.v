// writes every change of every gate for a while, for run.sh
`timescale 1ns / 1ps

module dump;
  reg [2047:0] file;
  real from;
  initial
    if ($value$plusargs("vcd=%s", file) && $value$plusargs("from=%f", from)) begin
      #(from);
      $dumpfile(file);
      $dumpvars(2, tb.user_project);
    end
endmodule
