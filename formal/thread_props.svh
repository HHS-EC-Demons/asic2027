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
    // a timed event fires on its exact clock, or late is set and stays set
    if ($past(go & is_time & ~m_tape & (now != d) & ~load)) late_is_told : assert (late);
    if ($past(late & ~load)) late_is_kept : assert (late);
    if ($past(run & is_time & (clock == d) & ~bad & ~gone & ~load & ~die & ~(x_here & (x_idle | x_halt))))
      due_event_fires : assert ($past(go));
    // a word written into an empty register stays until some burst takes it
    if ($past(wb_en & (wb_dst == 4'd5) & (hs != H_OUT) & ~load & ~arm & ~deliver & ~(x_here & x_idle)))
      word_is_kept : assert (hs == H_OUT);
    // nothing left over from an earlier owner of this slot
    if ($past(load)) starts_clean : assert (~run & ~rf & ~late & (w == W_NONE));
  end
