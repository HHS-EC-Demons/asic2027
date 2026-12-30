// pads of plain.v, as pads.py writes these for a netlist
static const int PADS = 8;
// pad 0 rx
// pad 1 tx
// pad 2 spare[0]
// pad 3 spare[1]
// pad 4 led[0]
// pad 5 led[1]
// pad 6 led[2]
// pad 7 led[3]
#define SECOND 170, 171
static const int P_rx = 0;
static const int P_tx = 1;
static const int P_pmod = -1;
static const int P_spare = 2;
static const int P_flash_cs = -1;
static const int P_flash_mosi = -1;
static const int P_flash_miso = -1;
static const int P_phy_mdc = -1;
static const int P_phy_mdio = -1;
static const int P_phy_rst_n = -1;
static const int P_ps2_clk = -1;
static const int P_ps2_data = -1;
static const int P_led = 4;
static const int P_flash_clk = -1;
