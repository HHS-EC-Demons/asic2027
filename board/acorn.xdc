## acorn cle 215, names from acorn.v
set_property -dict { PACKAGE_PIN J19 IOSTANDARD DIFF_SSTL15 } [get_ports { clk200_p }]
set_property -dict { PACKAGE_PIN H19 IOSTANDARD DIFF_SSTL15 } [get_ports { clk200_n }]
create_clock -period 5.000 [get_ports { clk200_p }]
set_property -dict { PACKAGE_PIN J2 IOSTANDARD LVCMOS33 PULLTYPE PULLUP } [get_ports { rx }]
set_property -dict { PACKAGE_PIN K2 IOSTANDARD LVCMOS33 DRIVE 4 } [get_ports { tx }]

## two spare wires of its connector P2
set_property -dict { PACKAGE_PIN J5 IOSTANDARD LVCMOS33 PULLTYPE PULLUP DRIVE 4 } [get_ports { spare[0] }]
set_property -dict { PACKAGE_PIN H5 IOSTANDARD LVCMOS33 PULLTYPE PULLUP DRIVE 4 } [get_ports { spare[1] }]

## flash
set_property -dict { PACKAGE_PIN T19 IOSTANDARD LVCMOS33 PULLTYPE PULLUP DRIVE 8 } [get_ports { flash_cs }]
set_property -dict { PACKAGE_PIN P22 IOSTANDARD LVCMOS33 PULLTYPE PULLUP DRIVE 8 } [get_ports { flash_mosi }]
set_property -dict { PACKAGE_PIN R22 IOSTANDARD LVCMOS33 PULLTYPE PULLUP DRIVE 8 } [get_ports { flash_miso }]
set_property -dict { PACKAGE_PIN P21 IOSTANDARD LVCMOS33 PULLTYPE PULLUP DRIVE 8 } [get_ports { flash_wp }]
set_property -dict { PACKAGE_PIN R21 IOSTANDARD LVCMOS33 PULLTYPE PULLUP DRIVE 8 } [get_ports { flash_hold }]

## lights
set_property -dict { PACKAGE_PIN G3 IOSTANDARD LVCMOS33 } [get_ports { led[0] }]
set_property -dict { PACKAGE_PIN H3 IOSTANDARD LVCMOS33 } [get_ports { led[1] }]
set_property -dict { PACKAGE_PIN G4 IOSTANDARD LVCMOS33 } [get_ports { led[2] }]
set_property -dict { PACKAGE_PIN H4 IOSTANDARD LVCMOS33 } [get_ports { led[3] }]
