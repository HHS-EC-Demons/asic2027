// what a recorded device said, in words for whoever reads no bytes, or "" where our words hold too little for this
const byte = (word) => word >> 1 & 255; // of i2c, whose last bit is an answer
const first = (word) => word >> 15 === 1;
const steps = (n, more, less) => (n ? [`${Math.abs(n)} step${n * n > 1 ? "s" : ""} ${n > 0 ? more : less}`] : []);
const decimal = (v) => (v >> 4) * 10 + (v & 15);
const two = (n) => String(n).padStart(2, "0");
const text = (letters) => letters.join("").trim();

// reports a usb device sent, each without its checksum
function reports(words) {
  const all = [];
  words.forEach((word, i) => {
    if (word !== 0x80c3 && word !== 0x804b) return;
    const next = words.findIndex((w, j) => j > i && first(w));
    all.push(words.slice(i + 1, (next < 0 ? words.length : next) - 2));
  });
  return all;
}

// what an i2c controller read from one place of a device
function read(words, device, place, size) {
  const at = words.findIndex((w, i) => first(w) && byte(w) === (device << 1 | 1) && byte(words[i - 1]) === place && byte(words[i - 2]) === device << 1);
  const found = at < 0 ? [] : words.slice(at + 1, at + 1 + size);
  return found.length === size && !found.some(first) ? found.map(byte) : null;
}

const MEANS = {
  // each report holds buttons, then how far a mouse went to its right and towards whoever holds it
  mouse(words) {
    const [x, y] = reports(words).reduce(([x, y], r) => [x + (r[1] << 24 >> 24), y + (r[2] << 24 >> 24)], [0, 0]);
    const all = [...steps(x, "right", "left"), ...steps(y, "down", "up")];
    return all.length ? `This mouse moved ${all.join(" and ")}.` : "Nobody moved this mouse.";
  },
  controller(words) {
    const last = byte(words[6]), held = ["Z", "C"].filter((_, i) => !(last >> i & 1));
    return `Somebody ${held.length ? `holds button ${held.join(" and ")}` : "holds no button"} of this game controller.`;
  },
  // a maker's three letters, then a year and a name
  monitor(words, letters) {
    const all = words.map(byte), at = all.findIndex((_, i) => all[i] === 0 && all.slice(i + 1, i + 7).every((v) => v === 255) && all[i + 7] === 0);
    const id = all[at + 8] << 8 | all[at + 9], maker = String.fromCharCode(...[10, 5, 0].map((by) => 64 + (id >> by & 31)));
    return at < 0 || !text(letters) ? "" : `This is a ${maker === "SAM" ? "Samsung " : ""}${text(letters)} monitor from ${1990 + all[at + 17]}.`;
  },
  clock(words) {
    const now = read(words, 0x68, 0, 7)?.map(decimal), warm = read(words, 0x68, 0x11, 1);
    if (!now) return "";
    const day = new Date(Date.UTC(2000 + now[6], now[5] - 1, now[4])).toLocaleDateString("en-US", { dateStyle: "long", timeZone: "UTC" });
    return `This clock says ${now[2]}:${two(now[1])}:${two(now[0])} on ${day}${warm ? `, at ${warm[0]} degrees Celsius` : ""}.`;
  },
  // one wire brings a message, and our chip may read another one which fetches this message
  radio(words, letters) {
    if (text(letters)) return `This radio received "${text(letters)}".`;
    return words.includes(0x8061) ? "A controller fetches a message from this radio." : "";
  },
  bluetooth(_, letters) {
    const sent = text(letters).match(/JSDA=\d+,(\w+)/)?.[1];
    return sent ? `This Bluetooth module sends "${sent}".` : "";
  },
  // eight digits, a last one stands left
  display(words) {
    const digits = Array(8).fill(" ");
    words.forEach((w, i) => first(w) && (w & 255) > 0 && (w & 255) < 9 && (digits[8 - (w & 255)] = words[i + 1] < 10 ? words[i + 1] : " "));
    return digits.some((d) => d !== " ") ? `This display shows ${digits.join("").trim()}.` : "";
  },
  canboard: (words) => `This board sent ${words.filter(first).length} messages.`,
  debugger: (words) => (words[1] === 0x1477 && words[2] === 0x0bb1 ? "This debugger found an ARM Cortex-M0 chip." : ""),
};

export const meaning = (name, words, letters) => MEANS[name]?.(words, letters) ?? "";
