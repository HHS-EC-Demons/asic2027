# SPDX-License-Identifier: Apache-2.0
"""parts of sigrok's catalogue, each with traffic from its data sheet and what this traffic means

our chip plays both ends over its own pins in test_catalogue.py, and referee.py lets a decoder by other people
read these pins, which has to say what stands behind each line here
an spi line is "bytes sent / bytes answered", an i2c line is "w48 00 r48 19 80", all in hex, with t for a read
whose read bit is missing, a uart line starts with > from a host or < from a part, then hex or 'text', and a
1-wire line is what follows a reset, from a controller up to < and then from a part, and a jtag line is a scan of
an instruction or of data, its bits, what goes in and what comes out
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


class Uart(NamedTuple):
    lines: list
    baud: int
    wires: str = "rx=uo0"       # a host talks on uo0 and a part on uo1
    on: str = ""
    said: str = "(.+)"


class Onewire(NamedTuple):
    lines: list
    on: str = ""
    said: str = "(.+)"


class Jtag(NamedTuple):
    lines: list
    on: str = ""
    said: str = "(.+)"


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


def slots(text):
    """bytes after a reset, each with whether a part sends it"""
    out, _, back = text.partition("<")
    return [(v, False) for v in bytes.fromhex(out)] + [(v, True) for v in bytes.fromhex(back)]


def scan(text):
    """instruction or not, bits, and both values in words of 16 bits"""
    kind, n, out, _, back = text.split()
    return kind == "ir", int(n), *([int(v, 16) >> i & 0xFFFF for i in range(0, int(n), 16)] for v in (out, back))


def serial(text):
    """who talks, and which bytes"""
    rest = text[1:].strip()
    return text[0], [*(rest[1:-1].encode() + b"\r\n" if rest[0] == "'" else bytes.fromhex(rest))]


def block(size, places):
    """memory of a part in hex, 0 where nothing else is said"""
    b = bytearray(size)
    for at, v in places.items():
        v = v if isinstance(v, bytes) else bytes.fromhex(v)
        b[at:at + len(v)] = v
    return b


def summed(b, first, last):
    """fills in a sum of bytes, as plugs in a rack have"""
    b[last] = sum(b[first:last]) & 255
    return b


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
    # a640 and ced4 are missing, since faults of this decoder stop it there
    "rfm12": Spi([
        ("80 d8", "Frequency: 433MHz", "Capacitance: 12.5pF"),
        ("82 d9", "Power management"),
        ("c6 47", "4.8kbps"),
        ("94 a0", "VDI: Fast", "Bandwidth: 134kHz", "LNA gain: 0dB", "RSSI threshold: -103"),
        ("c2 ac", "Clock recovery: auto mode", "Data filter: digital", "DQD threshold: 4"),
        ("ca 81", "FIFO trigger level: 8", "Synchron length: two bytes", "FIFO fill: Never", "Reset mode: non-sensitive"),
        ("c4 83", "Mode: During receiving", "Range: No limit"),
        ("98 50", "FSK frequency delta: 75kHz", "Relative power: 0B"),  # 0 dB, printed without a d
        ("cc 17", "Max bit rate: 256kbps, high noise"),
        ("e1 0a", "Time:   21.10"),
        ("c8 0e", "Low duty cycle command"),
        ("c0 40", "Clock output: 1.66MHz", "Low battery voltage: 2.25V"),
        ("b8 55", "Data: 85"),
        ("b0 00 / 00 aa", "Data: AA"),
        ("00 00 / 80 00", "Status read command", "Received data in FIFO"),
    ], said="([A-Z][^:]*: .*|.*kbps|Power management|Low duty cycle command|Status read command"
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

MONITOR = block(128, {
    0: "00 ff ff ff ff ff ff 00", 8: "63 3a 34 12 01 00 00 00 34 24 01 03",
    20: "80 30 1b 78 0a", 25: "ee 91 a3 54 4c 99 26 0f 50 54", 35: "21 08 00", 38: "01 " * 16,
    54: "02 3a 80 18 71 38 2d 40 58 2c 45 00 e0 0e 11 00 00 1e",
    72: b"\0\0\0\xfc\0MADE UP FHD\n ", 90: b"\0\0\0\xff\0TEST0001\n    ", 108: b"\0\0\0\xfd\0;=BD\x0f\0\n      ",
})
MONITOR[127] = -sum(MONITOR) & 255

PLUG = summed(summed(block(224, {
    0: "06", 96: "28 80 00 00 00 00 15 b3 0b b8", 127: "01", 128: "06 90 07 40", 139: "80 63 6b 0a", 147: "40",
    148: b"MADE UP OPTICS  ", 164: "f8", 168: b"XFP-10G-LR-TEST A1", 186: "66 58 0f a0 46", 192: "7d 96 af 00",
    196: b"TEST0001        261229  ", 220: "08 60",
}), 128, 191), 192, 223)

I2C = {
    # thermometer, its decoder only knows reads of its first register
    "lm75": I2c([
        ("r48 19 80", "Temperature: 25.5 °C", "Temperature: 298.6 K"),
        ("r48 00 80", "Temperature: 0.5 °C", "Temperature: 273.6 K"),
        ("r48 7d 00", "Temperature: 125.0 °C", "Temperature: 398.1 K"),
    ]),
    # clock
    "ds1307": I2c([
        ("w68 00 56 34 12 05 31 12 26 10", "Written date/time: Thursday, 31.12.2026 12:34:56"),
        ("w68 00 r68 56 34 12 05 31 12 26 10", "Read date/time: Thursday, 31.12.2026 12:34:56"),
    ], said="(.* date/time: .*)", khz=100),
    # clock
    "rtc8564": I2c([
        ("w51 02 56 34 12 31 04 12 26", "Write date/time: 31.12.26 12:34:56"),
        ("w51 02 r51 56 34 12 31 04 12 26", "Read date/time: 31.12.26 12:34:56"),
    ], said="(.* date/time: .*)"),
    # 16 more pins
    "mcp230xx": I2c([
        ("w20 00 f0 0f", "Write IODIRA: F0", "Write IODIRB: 0F"),
        ("w20 12 55 aa", "Write GPIOA: 55", "Write GPIOB: AA"),
        ("w20 12 r20 a5 5a", "Read GPIOA: A5", "Read GPIOB: 5A"),
    ]),
    # infrared thermometer, asked as its maker's own board does, which reads without a read bit
    "mlx90614": I2c([
        ("w00 07 t00 f7 3a bb", "Temperature: 28.75 °C", "Temperature: 301.90 K"),
        ("w00 06 t00 6b 39 b9", "Temperature: 20.83 °C", "Temperature: 293.98 K"),
    ], khz=100),
    # accelerometer
    "mxc6225xu": I2c([
        ("w15 00 r15 10 f0", "XOUT: 16", "YOUT: 240"),
        ("w15 02 r15 80", "INT = 1: Orientation changed or shake event occurred"),
        ("w15 03 41", "SHM = 1: Set shake mode to 1"),
    ], said="(XOUT: .*|YOUT: .*|INT = .*|SHM = .*)"),
    # hand controller with a stick
    # sigrok counts registers of a second read from 1, so one read has to do
    "nunchuk": I2c([
        ("w52 40 00", "Initialize Nunchuk"),
        ("r52 00 ff 7a 82 b0 e6", "Analog stick: 0/255, accelerometer: 489/522/707, Z: pressed, C: not pressed"),
    ], said="(Initialize Nunchuk|Analog stick: .*)", khz=100),
    # 8 more outputs
    "pca9571": I2c([
        ("w25 a5", "Outputs set: A5"),
        ("r25 a5", "Outputs read: A5"),
        ("w25 0f", "Outputs set: 0F"),
    ]),
    # 8 more pins
    "tca6408a": I2c([
        ("w20 03 0f", "Configuration register", "Configuration: 0F"),
        ("w20 01 50", "Output port", "Outputs set: 50"),
        ("w20 02 00", "Polarity inversion register", "Polarity inverted: 00"),
        ("w20 00 r20 3a", "Input port", "State of inputs: 3A"),
    ]),
    # two 16 bit converters
    "ltc26x7": I2c([
        ("w10 30 80 00", "CA2=GND CA1=GND CA0=GND", "Write and Power Up DAC", "DAC A", "2.048031V"),
        ("w10 31 40 00", "CA2=GND CA1=GND CA0=GND", "Write and Power Up DAC", "DAC B", "1.024016V"),
        ("w10 3f ff ff", "CA2=GND CA1=GND CA0=GND", "Write and Power Up DAC", "All DACs", "4.096000V", "4.096000V"),
    ], on=":chip=ltc2607:vref=4.096"),
    # copy protection of video links, version 1.4
    "hdcp": I2c([
        ("w3a 40 r3a 80", "1.4 Bcaps"),
        ("w3a 18 01 23 45 67 89 ab cd ef", "1.4 An - Session random number"),
        ("w3a 10 0f 0f 0f 0f 0f", "1.4 Aksv - Transmitter KSV"),
        ("w3a 00 r3a f0 f0 f0 f0 f0", "1.4 Bksv - Receiver KSV"),
        ("w3a 08 r3a 5a a5", "1.4 Ri' - Link Verification"),
        ("w3a 41 r3a 00 10", "1.4 Bstatus, 0 devices, depth 0, hdmi mode True"),
        ("w3a 50 r3a 04", "HDCP2"),
    ], khz=100),
    # key chip, its answers carry a crc
    "atsha204a": I2c([
        ("w64 03 07 02 00 00 00 1e 2d", "Word addr: COMMAND", "Count: 7", "Opcode: Read", "Zone: CONFIG, Length: 4 bytes",
         "Address: 00 00", "CRC: 1E 2D"),
        ("r64 07 01 23 6b 1f 70 d4", "Count: 7", "Data: 01 23 6b 1f", "CRC: 70 D4"),
        ("w64 03 07 1b 01 00 00 27 47", "Word addr: COMMAND", "Count: 7", "Opcode: Random", "Mode: 01", "Zero: 00 00",
         "CRC: 27 47"),
        ("r64 04 0f 23 42", "Count: 4", "Data: 0f", "CRC: 23 42", "Status: Execution error"),
    ]),
    # what a monitor tells about itself, here a made up one
    "edid": I2c([
        ("w50 00 r50 " + MONITOR.hex(" "), "Offset: 0", "Header pattern", "XYZ", "Product 0x1234", "Serial 1",
         "Manufactured week 52, 2026", "Version 1", "Revision 3", "Physical size: 48x27cm", "Gamma: 2.20",
         "Display type: RGB color", "Chromacity red: X 0.640, Y 0.330",
         "Supported established modes: 640x480@60Hz, 800x600@60Hz, 1024x768@60Hz", "Pixel clock: 148.50 MHz",
         "Horizontal active: 1920, blanking: 280", "Vertical active: 1080, blanking: 45", "Physical size: 480x270mm",
         "MADE UP FHD", "TEST0001", "Maximum pixel clock: 150MHz", "Extensions present: 0",
         f"Checksum: {MONITOR[127]} (OK)"),
    ], said="(Offset: .*|Header pattern|XYZ|Product .*|Serial \\d+|Manufactured .*|Version .*|Revision .*|Physical size: .*"
            "|Gamma: .*|Display type: .*|Chromacity red: .*|Supported established .*|Pixel clock: .*|.* active: .*"
            "|MADE UP .*|TEST.*|Maximum pixel .*|Extensions .*|Checksum: .*)$", khz=100),
    # plug for a 10 Gbit/s fibre, here a made up one
    "xfp": I2c([
        ("w50 00 r50 " + PLUG.hex(" "), "Module identifier: XFP", "Module temperature: 40.5 C",
         "Measured TX output power: 0.56 mW", "Measured RX input power: 0.30 mW", "Module identifier: XFP",
         "Extended id: Power level 3 module, CDR", "Connector: LC", "Transceiver compliance: 10GBASE-LR",
         "Serial encoding support: 64B/66B", "Maximum bit rate: 10.700 GB/s", "Link length (SMF): 10 km",
         "Vendor: MADE UP OPTICS", "Vendor part number: XFP-10G-LR-TEST", "Vendor revision: A1", "Wavelength: 1310 nm",
         "Maximum case temperature: 70 C", "Max power dissipation: 2.500 W", "Vendor serial number: TEST0001",
         "Manufacturing date: 2026-12-29"),
    ], said="((?:Module .*|Measured .*|Extended id|Connector|Transceiver .*|Serial .*|Maximum .*|Link length .SMF.|Vendor.*"
            "|Wavelength|Max power dissipation|Manufacturing date): .*)"),
}

UART = {
    # trace of a processor, here with text on port 0, which its decoder tells once 16 other bytes have passed
    "arm_itm": Uart([
        ("> 00 00 00 00 00 80", "Unhandled sync: 00 00 00 00 00 80"),
        ("> 01 48 01 65 01 6c 01 6c 01 6f",),
        ("> c0 09", "Timestamp: 9 (exact)"),
        ("> 17 50 01 00 08", "PC: 0x08000150"),
        ("> 0e 0f 10 0e 0f 20 0e 00 30", "Enter: SysTick", "SysTick", "Exit: SysTick", "Resume: Thread"),
        ("> 57 54 01 00 08 5e 00 20", "Watchpoint 1: PC 0x08000154", "Watchpoint 1: address 0x????2000"),
        ("> 9f 2a 00 00 00 05 20 70", "Watchpoint 1: Write data 0x0000002a", "DWT events: Cyc", "Overflow"),
        ("> 03 78 56 34 12 0a 34 12", '0: "Hello"', "0: 0x12345678", "1: 0x1234"),
    ], baud=500000, said="(?!Unhandled sync: 00$)(.+)"),
    # two such traces in frames of 16 bytes, an even byte with bit 0 set changes stream
    "arm_tpiu": Uart([
        ("> ff ff ff 7f",),
        ("> 03 01 48 01 64 01 6c 01 6c 01 6e 0a 34 12 05 24", "0x01", "0x48", "0x01", "0x65", "0x01", "0x6c", "0x01",
         "0x6c", "0x01", "0x6f", "0x0a", "0x34", "0x12", "Stream 1"),
        ("> 10 22 03 33 0e 0f 10 0e 0e 20 16 50 00 00 08 73", "Stream 2", "0x0e", "0x0f", "0x10", "0x0e", "0x0f",
         "0x20", "0x17", "0x50", "0x01", "0x00", "0x08"),
    ], baud=500000),
    # every step of a processor, here in thumb code from 0x08000150 on
    "arm_etmv3": Uart([
        ("> 00 00 00 00 00 80", "Synchronization"),
        ("> 08 21 51 01 00 08", "I-Sync: Tracing enabled, PC 0x08000150, thumb state"),
        ("> 8c", "PC 0x08000150", "PC 0x08000152", "PC 0x08000154", "3 instructions executed"),
        ("> 75", "Branch to 0x08000174"),
        ("> c8", "PC 0x08000174", "PC 0x08000176", "PC 0x08000178",
         "2 instructions executed, 1 skipped due to condition codes"),
        ("> 81 44 1e", "Branch to 0x08000200, exception SysTick"),
        ("> 86", "PC 0x08000200", "PC 0x08000202", "Instruction 1 executed, instruction 2 skipped"),
        ("> 76", "Exception exit"),
        ("> fb 02", "Branch to 0x0800017a"),
        ("> 0c", "Trigger event"),
        ("> 84", "PC 0x0800017a", "1 instructions executed"),
    ], baud=500000),
    # display with its own processor, a host sets variables and this display repeats each
    "amulet_ascii": Uart([
        ("> d5 31 32 33 46", "Command: Set byte variable (SBV)", "Address: 0x12", "Value: 0x3F",
         "Command: Set byte variable (SBV)"),
        ("< e5 31 32 33 46", "Command: Set byte variable reply (SBVR)", "Address: 0x12", "Value: 0x3F",
         "Command: Set byte variable reply (SBVR)"),
        ("> d6 30 37 31 32 33 34", "Command: Set word variable (SWV)", "Address: 0x07", "Value: 0x1234",
         "Command: Set word variable (SWV)"),
        ("< e6 30 37 31 32 33 34", "Command: Set word variable reply (SWVR)", "Address: 0x07", "Value: 0x1234",
         "Command: Set word variable reply (SWVR)"),
        ("> d7 30 31 48 69 00", "Command: Set string variable (SSV)", "Address: 0x01", "Value: Hi",
         "Command: Set string variable (SSV)"),
        ("< f0", *["Command: Acknowledgment (ACK)"] * 2),
    ], baud=115200, wires="rx=uo0:tx=uo1", said="(Command: .*|Address: .*|Value: .*)"),
    # bluetooth module with commands as text
    "pan1321": Uart([
        ("< 'ROK'", "Device initialized correctly"),
        ("> 'AT+JSEC=4,1,04,1111'", 'Host set the Bluetooth PIN to "1111"'),
        ("< 'OK'", "Device acknowledged last command"),
        ("> 'AT+JSLN=4,demo'", 'Host set the Bluetooth name to "demo"'),
        ("< 'OK'", "Device acknowledged last command"),
        ("> 'AT+JAAC=1'", "Auto-accept new connections"),
        ("> 'AT+JSDA=4,ping'", "Sending 4 data bytes: 70 69 6e 67"),
        ("< 'ERR=2'", "Device sent error code 2"),
        ("> 'AT+JRES'", "Triggering a software reset"),
    ], baud=115200, wires="tx=uo0:rx=uo1",
        said="(Device .*|Host .*|Auto-accept new .*|Sending .*|Triggering .*)"),
}

ONEWIRE = {
    # switch with 8 pins
    "ds2408": Onewire([
        ("33 < 29 ab 34 12 00 00 00 23", "Reset/presence: true", "ROM: 0x230000001234ab29 (family code 0x29)"),
        ("cc 5a 0f f0 < aa 0f", "Reset/presence: true", "Channel Access Write (0x5a)",
         "Data: 0x0f (bit-inversion correct: 0xf0)", "Success"),
        ("cc f0 88 00 < 0f 0f ff 00 00 00 ff ff d0 01", "Reset/presence: true", "Read PIO Registers (0xf0)",
         "Target address: 0x0088", "Data: 0x0f", "Data: 0x0f", "Data: 0xff", "Data: 0x00", "Data: 0x00",
         "Data: 0x00", "Data: 0xff", "Data: 0xff", "Data: 0xd0", "Data: 0x01"),
        # its decoder leaves out a first sample, and a first answer to a reset of its latches
        ("cc f5 < 0f 0f 0e", "Reset/presence: true", "Channel Access Read (0xf5)", "PIO sample: 0x0f",
         "PIO sample: 0x0e"),
        ("cc c3 < aa aa", "Reset/presence: true", "Reset Activity Latches (0xc3)", "Success"),
    ]),
    # memory which wants a code of 20 bytes before a write, here a made up one
    "ds243x": Onewire([
        ("33 < 33 cd 78 56 00 00 00 04", "Reset/presence: true",
         "ROM: 0x040000005678cd33 (family code is 0x33, DS2432 detected)"),
        ("cc 0f 00 00 48 69 20 74 68 65 72 65 < 6c e4", "Reset/presence: true",
         "Function command: Write scratchpad (0x0f)", "Target address: 0x0000",
         "Data: 0x48,0x69,0x20,0x74,0x68,0x65,0x72,0x65", "CRC: ok"),
        ("cc aa < 00 00 5f 48 69 20 74 68 65 72 65 7a da", "Reset/presence: true",
         "Function command: Read scratchpad (0xaa)", "Target address: 0x0000", "Data status (E/S): 0x5f",
         "Data: 0x48,0x69,0x20,0x74,0x68,0x65,0x72,0x65", "CRC: ok"),
        ("cc 55 00 00 5f " + bytes(range(20)).hex(" ") + " < aa", "Reset/presence: true",
         "Function command: Copy scratchpad (0x55)", "Authorization pattern (TA1, TA2, E/S): 0x00,0x00,0x5f",
         "Message authentication code: " + ",".join(f"0x{v:02x}" for v in range(20)), "Operation succeeded"),
        ("cc f0 00 00 < 48 69 20 74", "Reset/presence: true", "Function command: Read memory (0xf0)",
         "Target address: 0x0000", "Data: 0x48", "Data: 0x69", "Data: 0x20", "Data: 0x74"),
    ]),
    # thermometer for chains, and its decoder wants an address in each frame
    "ds28ea00": Onewire([
        ("55 42 ef bc 9a 00 00 00 24 44 < 00 ff", "Reset/presence: true", "ROM: 0x240000009abcef42",
         "Function command: 0x44 'Convert temperature'", "Temperature conversion status: 0x00",
         "Temperature conversion status: 0xff"),
        ("55 42 ef bc 9a 00 00 00 24 be < 91 01 4b 46 7f ff 0c 10 70", "Reset/presence: true",
         "ROM: 0x240000009abcef42", "Function command: 0xbe 'Read scratchpad'",
         *[f"Scratchpad data: 0x{v}" for v in "91 01 4b 46 7f ff 0c 10 70".split()]),
    ]),
}

JTAG = {
    # debug port of a mips processor, which here fetches one instruction from a host and stores one word there
    # this decoder tells what a control scan held once a next scan ends, so our host looks there twice each time
    "jtag_ejtag": Jtag([
        ("ir 5 0a / 01", "CONTROL: Select EJTAG Control register (0x0A)"),
        ("dr 32 0004c000 / 4000c008",),
        ("dr 32 0004c000 / 4004c008", "CONTROL", "Don't finish processor access", "Read processor access",
         "No pending processor access"),
        ("ir 5 08 / 01", "ADDRESS: Select Address register (0x08)"),
        ("dr 32 0 / ff200200", "ADDRESS"),
        ("ir 5 09 / 01", "DATA: Select Data register (0x09)"),
        ("dr 32 3c02ff20 / 0", "DATA"),
        ("ir 5 1f / 01",),
        ("dr 2 1 / 2",),
        ("ir 5 0a / 01", "CONTROL: Select EJTAG Control register (0x0A)"),
        ("dr 32 0000c000 / 4004c008", "CONTROL"),
        ("dr 32 0004c000 / 400cc008", "CONTROL", "Finish processor access", "Read processor access",
         "Pending processor access", "PrAcc: Load/Fetch, A: 0xFF200200, D: 0x3C02FF20"),
        ("ir 5 08 / 01", "ADDRESS: Select Address register (0x08)"),
        ("dr 32 0 / ff200000", "ADDRESS"),
        ("ir 5 09 / 01", "DATA: Select Data register (0x09)"),
        ("dr 32 0 / deadbeef", "DATA"),
        ("ir 5 1f / 01",),
        ("dr 2 1 / 2",),
        ("ir 5 0a / 01", "CONTROL: Select EJTAG Control register (0x0A)"),
        ("dr 32 0000c000 / 400cc008", "CONTROL"),
        ("dr 32 0004c000 / 4000c008", "CONTROL", "Finish processor access", "Write processor access",
         "Pending processor access", "PrAcc: Store, A: 0xFF200000, D: 0xDEADBEEF"),
        ("ir 5 01 / 01", "IDCODE: Select Device Identification (ID) register (0x01)"),
        ("dr 32 0 / 04307053", "DEVICE_ID"),
        ("ir 5 03 / 01", "IMPCODE: Select Implementation register (0x03)"),
        ("dr 32 0 / 60414000", "IMPLEMENTATION"),
        ("ir 5 0e / 01", "FASTDATA: Select the Data and Fastdata registers (0x0E)"),
        ("dr 33 2468acf0 / 1", "FASTDATA", "0x12345678", "0x00000000"),
    ], said="([A-Z]+: Select.*|[A-Z_]+$|PrAcc: .*|0x[0-9A-F]{8}$|.* processor access$)"),
    # two devices behind each other, 5 bits for a boundary scan and 4 for a cortex m3
    "jtag_stm32": Jtag([
        ("ir 9 1fe / 011", "IR: IDCODE"),
        ("dr 33 0 / 3ba00477", "IDCODE: 0x3ba00477 (ARM Ltd.: JTAG-DP/JTAG-DP)"),
        ("ir 9 1fa / 011", "IR: DPACC"),
        ("dr 36 280000002 / 2", "New transaction: DATA: 0x50000000, A: DP CTRL/STAT, RnW: Write request",
         "Previous transaction result: DATA: 0x0, ACK: OK/FAULT"),
        ("ir 9 1fa / 011", "IR: DPACC"),
        ("dr 36 3 / 2", "New transaction: DATA: 0x0, A: DP CTRL/STAT, RnW: Read request",
         "Previous transaction result: DATA: 0x0, ACK: OK/FAULT"),
        ("ir 9 1fa / 011", "IR: DPACC"),
        ("dr 36 7 / 780000002", "New transaction: DATA: 0x0, A: DP RDBUFF, RnW: Read request",
         "Previous transaction result: DATA: 0xf0000000, ACK: OK/FAULT"),
        ("ir 9 1fb / 011", "IR: APACC"),
        ("dr 36 700210002 / 2", "New transaction: DATA: 0xe0042000, A: 01, RnW: Write request",
         "Previous transaction result: DATA: 0x0, ACK: OK/FAULT"),
        ("ir 9 1fb / 011", "IR: APACC"),
        ("dr 36 7 / 2", "New transaction: DATA: 0x0, A: 11, RnW: Read request",
         "Previous transaction result: DATA: 0x0, ACK: OK/FAULT"),
        ("ir 9 1fa / 011", "IR: DPACC"),
        ("dr 36 7 / 1001b2082", "New transaction: DATA: 0x0, A: DP RDBUFF, RnW: Read request",
         "Previous transaction result: DATA: 0x20036410, ACK: OK/FAULT"),
        ("ir 9 1ff / 011", "IR: BYPASS"),
        ("dr 2 1 / 0", "BYPASS: 01"),
    ], said="(IR: .*|IDCODE: .*|BYPASS: .*|New transaction: .*|Previous transaction .*)"),
}

# cases below have a test each, with what one decoder says about these wires

# optical mouse on one data wire, a write, or a register and what this part answers
MOUSE = [
    ("00 < 12", "Product_ID: 18"),
    ("01 < 01", "Revision_ID: 1"),
    ("ba 5a", "Chip_Reset: 0x5a"),
    ("8d 01", "Mouse_Control: 0x1"),
    ("02 < 80", "Motion: 128"),
    ("03 < fb", "Delta_X: 251"),
    ("04 < 07", "Delta_Y: 7"),
    ("05 < 4a", "SQUAL: 74"),
    ("63 < 81", "Motion_Burst: 129"),
]

# colour display, a command and its data in each frame, and a decoder tells of a command once a next one comes
SCREEN = [
    ("01", "SWRESET: Software reset"),
    ("11", "SLPOUT: Sleep out & booster on"),
    ("b1 01 2c 2d", "FRMCTR1: Frame rate control (in normal mode / full colors)"),
    ("c0 a2 02 84", "PWCTR1: Power control 1"),
    ("c5 0e", "VMCTR1: VCOM control 1"),
    ("20", "INVOFF: Display inversion off"),
    ("36 c8", "MADCTL: Memory data address control"),
    ("3a 05", "COLMOD: Interface pixel format"),
    ("2a 00 02 00 81", "CASET: Column address set"),
    ("2b 00 03 00 82", "RASET: Row address set"),
    ("e0 02 1c 07 12 37 32 29 2d 29 25 2b 39 00 01 03 10",
     "GMCTRP1: Gamma '+'polarity correction characteristics setting"),
    ("13", "NORON: Partial off (normal)"),
    ("29", "DISPON: Display on"),
    ("2c f8 00 07 e0 00 1f ff ff", "RAMWR: Memory write"),
    ("28", "DISPOFF: Display off"),
    ("00", None),
]

# fibre module, registers of its mdio side, what each one holds, and what a decoder calls it
FIBRE = [
    (0x8000, 0x000E, "CFP NVR 1: Basic ID register", "Module identifier: CFP"),
    (0x8081, 0x0041, "CFP NVR 2: Extended ID register"),
    (0x8102, 0x0028, "CFP NVR 3: Network lane specific register"),
    (0x8183, 0x00C4, "CFP NVR 4"),
    (0x8404, 0x0055, "Vendor NVR 1: Vendor data register"),
    (0x8485, 0x00AA, "Vendor NVR 2: Vendor data register"),
    (0x8806, 0x0017, "User NVR 1: User data register"),
    (0x8887, 0x0099, "User NVR 2: User data register"),
    (0xA010, 0x6000, "CFP Module VR 1: CFP Module level control and DDM register"),
    (0xA0A0, 0x8421, "MLG VR 1: MLG Management Interface register"),
]

KNOB = [5, -3, 12, -20, 1, 6]           # edges of a rotary encoder, one turn of a hand after another
DIGITS = [1, 2, 0x13, 10], "1 2 3. A"   # words for four digits, and what these show
SERVO = [650, 1510, 2350]               # us, one frame of 3 ms after another


def knob(moves):
    """what a reader of two gray coded wires says at each edge, an old place of four, an old step and an old count"""
    said, place, step, count = [], 0, None, 0
    for way in (d for m in moves for d in [1 if m > 0 else -1] * abs(m)):
        said.append(str(place))
        if step not in (None, way):
            said.append(f"{step:+d}")
        said.append(str(count))
        place, step, count = (place + way) % 4, way, count + way
    return said
