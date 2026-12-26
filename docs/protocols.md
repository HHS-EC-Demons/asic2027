# Protocols

Every row runs in simulation against a separate model of its other side, at rates given here.

## Serial

| Protocol | Role | Program | Rate | Test |
|---|---|---|---|---|
| UART, 5 to 9 bits, any parity | send | `uart_any_tx` | 300 baud to 15 Mbaud | `test_uart` |
| UART, 5 to 9 bits, any parity | receive, 3% off | `uart_any_rx` | 300 baud to 6 Mbaud, and 7.5 Mbaud with a start check one clock late | `test_uart` |
| UART at an unknown rate and polarity | receive | `uart_late` | 115,200 and 921,600 baud | `test_tape` |
| RS-485 | half duplex node | `rs485` | 115,200 baud to 6 Mbaud | `test_rs485` |
| Modbus RTU | responder | `modbus` | 19,200 baud 2% off, and 115,200 baud | `test_modbus`, `test_modbus_slow` |
| LIN 2.x | commander | `lin_cmd` | 19,200 baud | `test_lin` |
| LIN 2.x | responder, learns rate | `lin_resp` | 2,400 to 20,100 baud | `test_lin_resp`, `test_lin_slow` |
| DMX512 | both | `dmx_tx`, `dmx_rx` | 250 kbaud, 2% off | `test_dmx` |
| MIDI | both | `midi_tx`, `midi_rx` | 31,250 baud, 1% off | `test_midi` |
| SBUS | both | `sbus_tx`, `sbus_rx` | 100 kbaud, 2% off | `test_sbus` |
| IrDA SIR | both | `irda` | 9,600 and 115,200 baud, 2% off | `test_irda` |
| ISO 7816 T=0 | reader and card | `iso7816` | 31, 93 and 372 clocks a bit | `test_iso7816` |
| DALI | controller and gear | `dali_ctrl`, `dali_gear` | 1,200 baud | `test_dali_ctrl`, `test_dali_gear`, `test_dali_others` |
