# SPDX-License-Identifier: Apache-2.0
"""parts of sigrok's catalogue, each with traffic from its data sheet and what this traffic means

our chip plays both ends over its own pins in test_catalogue.py, and referee.py lets a decoder by other people
read these pins, which has to say what stands behind each line here
an spi line is "bytes sent / bytes answered", an i2c line is "w48 00 r48 19 80", all in hex, with t for a read
whose read bit is missing
"""

from typing import NamedTuple


class Spi(NamedTuple):
    lines: list                 # traffic, then what a decoder should say about it
    mode: int = 0
    on: str = ""                # options of its decoder
    said: str = "(.+)"          # which of its words count
    turned: bool = False        # select is high in a frame


class I2c(NamedTuple):
    lines: list
    on: str = ""
    said: str = "(.+)"
    khz: int = 400


def frame(text):
    """bytes sent and bytes answered, both of one length"""
    out, _, back = text.partition("/")
    out, back = bytes.fromhex(out), bytes.fromhex(back)
    n = max(len(out), len(back))
    return [*out.ljust(n, b"\0")], [*back.ljust(n, b"\0")]


def message(text):
    """parts of one message, each a direction, an address and its bytes"""
    parts = []
    for word in text.split():
        if len(word) == 3:
            parts.append((word[0], int(word[1:], 16), []))
        else:
            parts[-1][2].append(int(word, 16))
    return parts


SPI = {
    # 12 bit converter with outputs of 1 mV a step
    "ad5626": Spi([
        ("00 00", "0.000V"),
        ("09 29", "2.345V"),
        ("0f ff", "4.095V"),
    ]),
    # 12 bit sampler, a frame of 8 clocks sends it to sleep and a next one wakes it up
    "ad79x0": Spi([
        ("/ 08 00", "Normal Mode", "Complete conversion", "1.650403V"),
        ("/ 0c 35", "Normal Mode", "Complete conversion", "2.518315V"),
        ("/ 00", "Power Down Mode", "Invalid data"),
        ("/ 0f ff", "Power Up Mode", "Invalid data"),
        ("/ 00 01", "Normal Mode", "Complete conversion", "0.000806V"),
    ], on=":vref=3.3"),
    # three phase energy meter
    "ade77xx": Spi([
        ("93 04", "OPMODE: 0x4"),
        ("9c 01 00", "LINECYC: 0x100"),
        ("01 / 00 12 34", "AWATTHR: 0x1234"),
        ("0a / 00 01 e2 40", "AIRMS: 0x1e240"),
        ("7f / 00 44", "Version: 0x44"),
    ], mode=1),
    # synthesizer up to 4.4 GHz, 32 bits a register with its number in 3 low bits
    "adf435x": Spi([
        ("00 58 00 05", "Register: 5", "LD Pin Mode: Digital Lock Detect"),
        ("00 8c 80 3c", "Register: 4", "Output Power: +5dBm", "Output Enable: Enabled", "Feedback Select: Fundamental"),
        ("00 00 04 b3", "Register: 3", "Clock Divider: 150"),
        ("18 00 4e 42", "Register: 2", "R Counter: 1", "MUXOUT: Digital Lock Detect"),
        ("08 00 80 11", "Register: 1", "MOD: 2", "Phase: 1"),
        ("00 30 00 00", "Register: 0", "FRAC: 0", "INT: 96"),
    ], said="((?:Register|LD Pin Mode|Output Power|Output Enable|Feedback Select|Clock Divider|R Counter|MUXOUT|MOD|Phase"
            "|FRAC|INT): .*)"),
    # accelerometer
    "adxl345": Spi([
        ("80 / 00 e5", "READ REG", "ADDRESS: 0x00", "0", "229"),
        ("2c 0a", "WRITE REG", "ADDRESS: 0x2C", "100.000000"),
        ("31 0b", "WRITE REG", "ADDRESS: 0x31", "Full resolution", "+/-16 g"),
        ("2d 08", "WRITE REG", "ADDRESS: 0x2D", "Measurement mode"),
        ("f2 / 00 10 00 f0 ff 00 01", "READ REG", "ADDRESS: 0x32", "16", "X: 0x0010", "240", "Y: 0xFFF0", "0", "Z: 0x0100"),
    ], mode=3, said=r"((?:READ|WRITE) REG|ADDRESS: .*|[XYZ]: .*|\d+|\d+\.\d+|Full resolution|\+/-.*|Measurement mode)$"),
    # programming an atmega328p in its circuit, select is its reset pin
    "avr_isp": Spi([
        ("ac 53 00 00 30 00 00 00 30 00 01 00 30 00 02 00 50 00 00 00 ac 80 00 00"
         " 40 00 00 0c 48 00 00 94 4c 00 00 00 20 00 00 00 28 00 00 00"
         " / 00 ac 53 00 00 30 00 1e 00 30 00 95 00 30 00 0f 00 50 00 62 00 ac 80 00"
         " 00 40 00 00 00 48 00 00 00 4c 00 00 00 20 00 0c 00 28 00 94",
         "Programming enable", "Vendor code: 0x1e (Atmel)", "Part family / memory size: 0x95", "Part number: 0x0f",
         "Device: Atmel ATmega328P", "Read fuse bits: 0x62", "Chip erase", "Load program memory page Low: [0x000]: 0x0c",
         "Load program memory page High: [0x000]: 0x94", "Write program memory page: 0x00",
         "Read program memory Low: [0x000]: 0x0c", "Read program memory High: [0x000]: 0x94"),
    ]),
    # radio below 1 GHz
    "cc1101": Spi([
        ("30", "Strobe SRES", "Status = 00; STATE is IDLE, 0 bytes free in TX FIFO"),
        ("02 06", "Status = 00; STATE is IDLE, 0 bytes free in TX FIFO", "Write: IOCFG0 (02) = 06"),
        ("4d 10 a7 62", "Status = 00; STATE is IDLE, 0 bytes free in TX FIFO", "Burst write: FREQ2 (0D) = 10 A7 62"),
        ("8d / 0f 10", "Status = 0F; STATE is IDLE, 15 bytes free in TX FIFO", "Read: FREQ2 (0D) = 10"),
        ("cd / 0f 10 a7 62", "Status = 0F; STATE is IDLE, 15 bytes available in RX FIFO",
         "Burst read: FREQ2 (0D) = 10 A7 62"),
        ("f1 / 0f 14", "Status = 0F; STATE is IDLE, 15 bytes available in RX FIFO", "Status read: VERSION (31) = 14"),
        ("7f 03 aa bb cc / 0f 0f 0f 0f 0f", "Status = 0F; STATE is IDLE, 15 bytes free in TX FIFO",
         "Burst write: FIFO (3F) = 03 AA BB CC"),
        ("35 / 0f", "Strobe STX", "Status = 0F; STATE is IDLE, 15 bytes free in TX FIFO"),
        ("36 / 2f", "Strobe SIDLE", "Status = 2F; STATE is TX, 15 bytes free in TX FIFO"),
    ]),
    # ethernet controller, its registers lie in four banks
    "enc28j60": Spi([
        ("ff", "System Reset Command"),
        ("1d / 00 01", "Read Control Register", "Reg ESTAT", "Data 0x01"),
        ("40 00", "Write Control Register", "Reg ERDPTL", "Data 0x00"),
        ("9f 02", "Bit Field Set", "Reg ECON1", "Data 0b00000010"),
        ("bf 01", "Bit Field Clear", "Reg ECON1", "Data 0b00000001"),
        ("00 / 00 00 0d", "Read Control Register", "Reg MACON1", "Dummy Byte", "Data 0x0D"),
        ("7a 0e 45 00", "Write Buffer Memory: Length 3", "Data 0x0E", "Data 0x45", "Data 0x00"),
        ("3a / 00 11 22 33", "Read Buffer Memory: Length 3", "Data 0x11", "Data 0x22", "Data 0x33"),
    ]),
    # 20 bit converter with two inputs
    "ltc242x": Spi([
        ("/ 28 00 00", "2.500002V"),
        ("/ 64 00 00", "1.250001V"),
    ], on=":vref=5.0"),
    # driver of 8 digits
    "max72xx": Spi([
        ("0f 00", "Display test: off"),
        ("0c 01", "Shutdown: off"),
        ("0b 07", "Scan limit: 8"),
        ("0a 08", "Intensity: 8"),
        ("09 ff", "Decode: 0b11111111"),
        ("01 03", "Digit 1: 03"),
        ("08 8f", "Digit 8: 8F"),
    ]),
    # radio of 802.15.4, short and long addresses
    "mrf24j40": Spi([
        ("55 07", "SOFTRST: 0x7"),
        ("2f 98", "PACON1: 0x98"),
        ("66 / 00 6d", "GPIO: 0x6d"),
        ("c0 10 03", "RFCON0: 0x3"),
        ("c0 00 / 00 00 5a", "RFCON0: 0x5a"),
    ]),
    # radio at 2.4 GHz
    "nrf24l01": Spi([
        ("20 0b / 0e", 'Reg STATUS = "0E"', 'Cmd W_REGISTER: CONFIG = "0B"'),
        ("25 4c / 0e", 'Reg STATUS = "0E"', 'Cmd W_REGISTER: RF_CH = "4C"'),
        ("30 e7 c2 b1 a0 15 / 0e", 'Reg STATUS = "0E"', 'Cmd W_REGISTER: TX_ADDR = "15A0B1C2E7"'),
        ("a0 48 65 6c 6c 6f / 0e", "Cmd W_TX_PAYLOAD", 'Reg STATUS = "0E"', 'TX payload = "Hello"'),
        ("07 / 2e 2e", 'Cmd R_REGISTER "STATUS"', 'Reg STATUS = "2E"', 'Reg STATUS = "2E"'),
        ("61 / 40 57 6f 72 6c 64", "Cmd R_RX_PAYLOAD", 'Reg STATUS = "40"', 'RX payload = "World"'),
        ("e1 / 0e", "Cmd FLUSH_TX", 'Reg STATUS = "0E"'),
        ("e2 / 0e", "Cmd FLUSH_RX", 'Reg STATUS = "0E"'),
        ("ff / 0e", "Cmd NOP", 'Reg STATUS = "0E"'),
    ]),
    # radio at 433, 868 and 915 MHz
    "nrf905": Spi([
        ("00 6c 0c 44 / 20", "CMD: W_CONFIG (WC)", "STAT = AM = 0 | DR = 1", "CFG_REG[0x0] -> CH_NO = 108",
         "CFG_REG[0x1] -> AUTO_RETRAN = 0 (No retransmission) | RX_RED_PWR = 0 (Normal operation) | PA_PWR = 3 (+10 dBm)"
         " | HFREQ_PLL = 0 (433 MHz) | CH_NO_8 = 0",
         "CFG_REG[0x2] -> TX_AFW (TX addr width) = 4 | RX_AFW (RX addr width) = 4"),
        ("14 / 20 04 e7", "CMD: R_CONFIG (RC)", "STAT = AM = 0 | DR = 1", "CFG_REG[0x4] -> TX_PW (TX payload width) = 4",
         "CFG_REG[0x5] -> RX_ADDR_0 = 231"),
        ("22 e7 c2 b1 a0 / 20", "CMD: W_TX_ADDRESS (WTA)", "STAT = AM = 0 | DR = 1", "Write TX addr: E7 C2 B1 A0"),
        ("20 01 02 03 04 / 20", "CMD: W_TX_PAYLOAD (WTP)", "STAT = AM = 0 | DR = 1", "Write TX payload.: 01 02 03 04"),
        ("24 / a0 0a 0b 0c 0d", "CMD: R_RX_PAYLOAD (RRP)", "STAT = AM = 1 | DR = 1", "Read RX payload: 0A 0B 0C 0D"),
    ], said="(.*?) ?$"),
    # radio at 433, 868 and 915 MHz with commands of 16 bits
    "rfm12": Spi([
        ("80 d8", "Frequency: 433MHz", "Capacitance: 12.5pF"),
        ("82 d9", "Power management"),
        ("a6 40", "F = 1600.0000"),
        ("c6 47", "4.8kbps"),
        ("94 a0", "VDI: Fast", "Bandwidth: 134kHz", "LNA gain: 0dB", "RSSI threshold: -103"),
        ("c2 ac", "Clock recovery: auto mode", "Data filter: digital", "DQD threshold: 4"),
        ("ca 81", "FIFO trigger level: 8", "Synchron length: two bytes", "FIFO fill: Never", "Reset mode: non-sensitive"),
        ("ce d4", "Pattern: D4"),
        ("c4 83", "Mode: During receiving", "Range: No limit"),
        ("98 50", "FSK frequency delta: 75kHz", "Relative power: 0dB"),
        ("cc 17", "Max bit rate: 256kbps, high noise"),
        ("e1 0a", "Time:   21.10"),
        ("c8 0e", "Low duty cycle command"),
        ("c0 40", "Clock output: 1.66MHz", "Low battery voltage: 2.25V"),
        ("b8 55", "Data: 85"),
        ("b0 00 / 00 aa", "Data: AA"),
        ("00 00 / 80 00", "Status read command", "Received data in FIFO"),
    ], said="([A-Z][^:]*: .*|F = .*|.*kbps|Power management|Low duty cycle command|Status read command"
            "|Received data in FIFO)$"),
    # coloured lamps, three bytes each
    "rgb_led_spi": Spi([
        ("ff 80 00 00 ff 10 01 02 03", "#ff8000", "#00ff10", "#010203"),
    ]),
    # link of a disk controller, both sides send at once
    "ssi32": Spi([
        ("01 00 04 5a de ad be ef / 02 01 02 a5 12 34", "> CTRL:0x01, LUN:0x00, SIZE:0x04, CRC:0x5a, DATA:0xdeadbeef",
         "< CTRL:0x02, LUN:0x01, SIZE:0x02, CRC:0xa5, DATA:0x1234"),
        ("81 00 00 00 / 82", "> ACK:0x81", "< ACK:0x82"),
    ], on=":msgsize=8"),
    # reader of contactless cards
    "st25r39xx_spi": Spi([
        ("c1", "Cmd SET_DEFAULT"),
        ("02 c8", "Write: OPCTRL (02) = C8"),
        ("42 / 00 c8", "Read: OPCTRL (02) = C8"),
        ("fb 0b 40", "WriteB: P2PRXCONF (0B) = 40"),
        ("80 26", "FIFOW: 26"),
        ("c6", "Cmd TXREQA"),
        ("9f / 00 44 00", "FIFOR: 44 00"),
    ], mode=1),
    # 16 words of memory
    "x2444m": Spi([
        ("84", "WREN"),
        ("ab 12 34", "WRITE: 0x5 => 0x1234"),
        ("ae / 00 12 34", "READ: 0x5 => 0x1234"),
        ("81", "STO"),
        ("85", "RCL"),
        ("80", "WRDS"),
        ("82", "SLEEP"),
    ], turned=True),
}
