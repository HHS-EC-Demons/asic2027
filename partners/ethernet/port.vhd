-- SPDX-License-Identifier: Apache-2.0
-- plain wires around a 10BASE-T port by Nicolas Pouillon, so a verilog bench can hold it
library ieee;
use ieee.std_logic_1164.all;

library nsl_mii, nsl_8023;

entity eth_port is
  port (
    clk, rst_n, rx : in std_ulogic;
    give : in std_ulogic_vector(7 downto 0);
    give_on : in std_ulogic;
    taken, tx_p, tx_n, tx_on : out std_ulogic;
    got : out std_ulogic_vector(7 downto 0);
    got_on, got_now, link, turned, crash : out std_ulogic
    );
end entity;

architecture plain of eth_port is
  signal to_line, from_line : nsl_mii.flit.mii_flit_t;
begin
  to_line.data <= give;
  to_line.valid <= give_on;
  to_line.error <= '0';
  got <= from_line.data;
  got_on <= from_line.valid;

  inside : nsl_8023.mau_10baset.mau_10baset_mau
    generic map (
      clock_i_hz_c => 100000000,
      slow_timer_div_c => 16            -- 16 ms between link pulses take 1 ms here
      )
    port map (
      clock_i => clk,
      reset_n_i => rst_n,
      rx_i => rx,
      tx_p_o => tx_p,
      tx_n_o => tx_n,
      tx_en_o => tx_on,
      flit_i => to_line,
      ready_o => taken,
      flit_o => from_line,
      valid_o => got_now,
      link_up_o => link,
      polarity_inverted_o => turned,
      crs_o => open,
      col_o => open,
      tx_sfd_o => open,
      rx_sfd_o => open,
      collision_o => crash,
      late_collision_o => open,
      excessive_collision_o => open
      );
end architecture;
