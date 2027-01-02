// SPDX-License-Identifier: Apache-2.0
// included behind host_props.svh, tells how close two requests of a host for data memory can come
//   a command takes 8 bits, and a read asks with a first bit behind it, so 9 bits lie between two requests at least

  wire for_memory = (sent & ((kind == 2) | (kind == 4))) | (asked & ((kind == 3) | (kind == 5)));
  reg [3:0] bits;    // since a last request, up to 8
  reg [5:0] clocks;  // and clocks, up to 63
  always @(posedge clk or negedge rst_n)
    if (!rst_n) {bits, clocks} <= {4'd8, 6'd63};
    else if (for_memory) {bits, clocks} <= {4'd0, 6'd1};
    else begin
      if (bit_in & (bits != 8)) bits <= bits + 4'd1;
      if (~&clocks) clocks <= clocks + 6'd1;
    end
  wire [4:0] passed = ~body ? head : ~reading ? got : (got == 0) ? 5'd8 : got - 5'd1;  // bits of this frame behind a request
  always @* if (rst_n) begin
    if (for_memory) requests_apart : assert (clocks >= 9 * `GAP);
    bits_apart : assert (bits <= 8 & bits >= ((passed > 8) ? 5'd8 : passed));
    clocks_apart : assert (&clocks | (clocks >= bits * `GAP + since_in));
  end
  always @(posedge clk) if (rst_n) no_closer : cover (for_memory & (clocks == 9 * `GAP));
