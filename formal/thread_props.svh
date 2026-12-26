// SPDX-License-Identifier: Apache-2.0
// included at the end of thread.v

  reg f_past = 1'b0;
  always @(posedge clk) f_past <= rst_n;

  always @(posedge clk) if (f_past & rst_n) begin
    // a family where every guess failed keeps no pin change from any of them
    if ($past(fell)) wrong_guess_dropped : assert (~dd & ~cd);
    // a failed claim always sends a survivor to its handler, now or at its next port use
    if ($past(live_on & ~load & ~(x_here & x_halt)))
      goes_to_handler : assert (rf | (pc == $past(h)));
    // a removed copy is gone on next clock
    if ($past(die & ~load)) removed_at_once : assert (~alive & ~run);
    // registers of a copy start equal to its parent
    if ($past(load & ~load_fresh)) copy_is_exact : assert (ctx[173:16] == $past(load_ctx[173:16]));
    // nothing left over from an earlier owner of this slot
    if ($past(load)) starts_clean : assert (~run & ~rf & ~late & (w == W_NONE));
  end
