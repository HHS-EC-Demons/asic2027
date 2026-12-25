## How it works

First version, used to check every build step. A byte on DATA0 to DATA7 goes out on TX as UART at 115200 baud, with 8 data bits, no parity and 1 stop bit. BUSY stays high until TX finishes.

## How to test

Set clk to 60 MHz and pulse rst_n low. Put a byte on DATA0 to DATA7, then raise GO for at least 2 clocks and read TX with any 3.3 V UART adapter at 115200 baud.

## External hardware

3.3 V UART adapter
