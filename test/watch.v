// SPDX-License-Identifier: Apache-2.0
// writes what program memory holds, where a host starts threads, and how late each burst starts, for paced.py

`default_nettype none
`timescale 1ns / 1ps
`define CORE tb.user_project.u_core
`define CODE `CORE.u_imem.ram.i_SRAM_1P_behavioral_bm_bist.memory

module watch ();
  localparam N = 14;

  integer file, most, k, last;
  reg [16:0] slowest[0:511];  // clocks from a last event until this burst started, at most
  reg fresh, still;  // memory has changed since its last listing, and a reset goes on

  initial begin
    file  = $fopen("starts.txt", "w");
    fresh = 1'b1;
    still = 1'b0;
    most  = 0;
    for (k = 0; k < 512; k = k + 1) slowest[k] = 17'd0;
  end

  task list;
    begin
      last = 0;
      for (k = 0; k < 512; k = k + 1) begin
        slowest[k] = 17'd0;
        if ((^`CODE[k]) !== 1'bx && `CODE[k] != 32'd0) last = k;
      end
      $fwrite(file, "code");
      for (k = 0; k <= last; k = k + 1) $fwrite(file, " %h", `CODE[k]);
      $fwrite(file, "\n");
      fresh = 1'b0;
      most  = 0;
    end
  endtask

  always @(`CORE.alive) begin
    last = 0;
    for (k = 0; k < N; k = k + 1) if (`CORE.alive[k] === 1'b1) last = last + 1;
    if (last > most) most = last;
  end

  always @(posedge tb.clk) begin
    if (!tb.rst_n) begin
      if (!still) $fwrite(file, "reset\n");
      still = 1'b1;
      fresh = 1'b1;
    end else begin
      still = 1'b0;
      if (`CORE.h_imem) fresh = 1'b1;
      if (`CORE.h_took) begin
        if (fresh) list;
        $fwrite(file, "start %0d\n", `CORE.h_wdata[8:0]);
        $fflush(file);  // a run may get stopped
      end
    end
  end

  // one thread at most starts a burst on a clock, and tape stands still for a late one
  genvar g;
  generate
    for (g = 0; g < N; g = g + 1) begin : slot
      wire [16:0] ago = `CORE.slot[g].t.ago;
      always @(posedge tb.clk)
        if (tb.rst_n & `CORE.slot[g].t.arm & ~`CORE.slot[g].t.m_tape & ~ago[16])
          if (ago + 17'd1 > slowest[`CORE.x_pc]) begin
            slowest[`CORE.x_pc] = ago + 17'd1;
            $fwrite(file, "seen %0d %0d %0d\n", `CORE.x_pc, ago + 17'd1, most);
          end
    end
  endgenerate
endmodule
