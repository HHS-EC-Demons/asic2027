// programs which speak with each other on two of our chips
//   a, b    a program for each chip
//   wires   which pins are joined, nets() in duo.js tells how to write these
//   say     what both hosts do, orders() there tells how to write this
//   quick   constants which make slow wires quick enough to watch
//   ms      how long this talk takes
//   heard   what both hosts hear at least, q1 for words out of queue 1 and m16 for memory from word 16 on
export const PAIRS = [
  { a: "uart_tx", b: "uart_rx", wires: "tx uo0 ui0", say: ['"hello"', ""], ms: 1, heard: ["", 'q1 "hello"'] },
  { a: "i2c_ctrl", b: "i2c_regs", wires: "scl uio2 uio2, sda uio3 uio3", say: ["0x1A0 0x10 0xDE 0x2AD 0x1A0 0x10 0x1A1 0x400 0xE00", ""], ms: 1,
    heard: ["q1 0 0 0 0 0 0 0 0xDE 0xAD", "m0 0xDE 0xAD"] },
  { a: "spi_ctrl", b: "spi_regs", wires: "cs uio0 uio0, mosi uio1 uio1, miso uio2 uio2, sck uio3 uio3", say: ["2 0xDE 0x1AD wait 10 0x82 0 0x100", ""], ms: 1, heard: ["q1 0xFF 0xFF 0xFF 0xFF 0xDE 0xAD", "m2 0xDE 0xAD"] },
  { a: "can", b: "can", wires: "bus uo0 ui0, ui0 uo0, uo0 uo0", say: ["c1 0x4cd1 q0 3 0x123 1 2 3", "c1 0x4cd1 q0 2 0x321 7 8"], quick: [{ BIT: 120 }, { BIT: 120 }], ms: 1, heard: ["q1 2 0x321 7 8", "q1 3 0x123 1 2 3"] },
  { a: "usb_host", b: "usb_kbd", wires: "d+ uio0 uio0 low, d- uio1 uio1 uo0", say: ["", ""], ms: 5, heard: ["", ""] },
];
