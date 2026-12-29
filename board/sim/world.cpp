// SPDX-License-Identifier: Apache-2.0
// everything around a board in simulation, steered over stdin, one step is one clock of our chip

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <deque>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <vector>

#include "Vboard.h"
#include "pads.h"
#include "verilated.h"

using std::string;
using std::vector;

static Vboard* top;
static uint64_t now = 0;

// ---- wires, a net holds pads of our fpga and drivers of all other parts
enum { NONE = 2 };
enum { D_SERIAL = 96, D_MISO, D_MDIO, D_GPIO = 100, D_USB = 130, D_KEYS = 132, DRIVERS = 140 };
struct Net {
    int level = 1;
    bool slow = true;  // only a resistor made it high
    vector<int> pads, by;
    uint64_t fight = 0;
};
static vector<Net> nets;
static int net_of[DRIVERS], value[DRIVERS];
static uint64_t fights = 0, longest = 0;
static string where;
static void moved(int net, int level);

static int level(int d) { return nets[net_of[d]].level; }
static int at(int pad) { return pad < 0 ? -2 : net_of[pad]; }  // a board may lack a pad

// a usb cable pulls both wires low, and a resistor from pad pull lifts d-
static int usb_plus = -2, usb_minus = -2, usb_pull = -1;
static int rest(int n) { return n == at(usb_plus) ? 0 : n == at(usb_minus) ? value[usb_pull] == 1 : 1; }

static void feel(int p, int v) {
    if (v) top->pad_in[p / 32] |= 1u << p % 32;
    else top->pad_in[p / 32] &= ~(1u << p % 32);
}

// on a real acorn a fall takes one clock more than a rise through its spare pads, and on another one only through its second
static vector<int> falls;
static int soon = 0;  // a bit for each of these where a fall is as fast as a rise
static bool spare(int p) { return P_spare >= 0 && (p == P_spare || p == P_spare + 1); }

// a wire which only a resistor pulls up moves slowly, so a real acorn also saw pulses of 1 to 3 clocks up to 7 clocks
// beside such an edge, and now and then at rest
struct Move {
    uint64_t t;
    int pad, level;
};
static std::deque<Move> moves;
static uint32_t every = 0;  // one edge in so many has such a pulse
static uint32_t luck(uint32_t n) {
    static uint32_t s = 7;
    s = s * 1664525u + 1013904223u;
    return (s >> 8) % n;
}
static void still(int p) {
    for (size_t i = moves.size(); i--;)
        if (moves[i].pad == p) moves.erase(moves.begin() + i);
}
static void pulse(int p, int v, int from) {  // level v, but another one for a moment
    int length = 1 + luck(3), gap = 1 + luck(7);
    if (from) moves.push_back({now + from, p, v});
    moves.push_back({now + from + gap, p, 1 - v});
    moves.push_back({now + from + gap + length, p, v});
}

static void settle(int n) {
    Net& w = nets[n];
    bool lo = false, hi = false;
    for (int d : w.by) {
        lo |= value[d] == 0;
        hi |= value[d] == 1;
    }
    if (lo && hi) {
        if (!w.fight) w.fight = now + 1;
    } else if (w.fight) {
        uint64_t t = now + 1 - w.fight;
        w.fight = 0;
        if (t > 4) {
            fights++;
            if (t > longest) {
                longest = t;
                where = std::to_string(n);
            }
        }
    }
    int v = lo ? 0 : hi ? 1 : rest(n);
    if (v) w.slow = !hi;
    if (v == w.level) return;
    w.level = v;
    for (int p : w.pads) {
        if (spare(p)) still(p);
        if (spare(p) && every && w.slow && !luck(every)) {
            if (luck(2)) {
                pulse(p, v, 1);
            } else {  // a moment of its new level comes first
                int length = 1 + luck(3), gap = 1 + luck(7);
                moves.push_back({now + 1, p, v});
                moves.push_back({now + 1 + length, p, 1 - v});
                moves.push_back({now + 1 + length + gap, p, v});
            }
        } else if (!v && spare(p) && !(soon >> (p - P_spare) & 1)) falls.push_back(p);
        else feel(p, v);
    }
    moved(n, v);
}

static void drive(int d, int v) {
    if (value[d] == v) return;
    value[d] = v;
    if (net_of[d] >= 0) settle(net_of[d]);
    if (d == usb_pull) settle(at(usb_minus));
}

// clocks of a serial chip and of ours meet at any phase
static double chance() {
    static uint32_t s = 1;
    s = s * 1664525u + 1013904223u;
    return (s >> 8) / 16777216.0;
}

// ---- usb serial part of a board, seen from its laptop
struct Serial {
    double bit = 30;
    int bits = 8, stop = 1;
    char parity = 'N';
    std::deque<uint8_t> out;
    std::deque<uint8_t> in;
    uint32_t word = 0;
    int left = 0, bad = 0;
    double next = 0, look = 0;
    int got = -1;
    uint32_t have = 0;
    int last = 1;

    int odd(uint32_t v) { return __builtin_popcount(v & ((1u << bits) - 1)) & 1; }
    void step() {
        if (left == 0 && !out.empty()) {
            uint32_t v = out.front();
            out.pop_front();
            v &= (1u << bits) - 1;
            int n = 1 + bits;
            word = v << 1;
            if (parity != 'N') word |= (uint32_t)(odd(v) ^ (parity == 'O')) << n++;
            for (int i = 0; i < stop; i++) word |= 1u << n++;
            left = n;
            if (next < (double)now - 4) next = (double)now - chance();  // bytes in a row have no gap
            drive(D_SERIAL, 0);
            next += bit;
        } else if (left && (double)now >= next) {
            left--;
            word >>= 1;
            if (left) {
                drive(D_SERIAL, word & 1);
                next += bit;
            }
        }
        int v = level(P_tx);
        if (got < 0) {
            if (last && !v) {
                got = 0;
                have = 0;
                look = (double)now + bit / 2;
            }
        } else if ((double)now >= look) {
            have |= (uint32_t)v << got++;
            look += bit;
            int n = 1 + bits + (parity != 'N');
            if (got == 1 && v) got = -1;
            else if (got == n + 1) {
                uint32_t b = have >> 1 & ((1u << bits) - 1);
                if (!v || (parity != 'N' && (have >> (1 + bits) & 1) != (uint32_t)(odd(b) ^ (parity == 'O')))) bad++;
                in.push_back(b);
                got = -1;
            }
        }
        last = v;
    }
};
static Serial pc;

// ---- spi flash, first three clocks after a start never reach its pin
struct Flash {
    uint8_t id[6] = {0x01, 0x02, 0x15, 0x4D, 0x01, 0x80};  // s25fl032p of a basys 3
    Flash() {
        if (P_phy_mdc >= 0) id[1] = 0x20, id[2] = 0x18;  // s25fl128s of an arty
        if (P_spare >= 0) id[2] = 0x19;                  // s25fl256s of an acorn
    }
    int lost = 0, n = 0, bytes = 0;
    uint8_t in = 0, out = 0, cmd = 0;
    std::set<uint8_t> heard;  // commands since somebody looked
    uint32_t addr = 0;
    bool give = false;
    uint8_t cell(uint32_t a) { return (a * 37 + (a >> 8) * 11 + 5) & 255; }
    uint8_t table(uint32_t a) { return a < 4 ? "SFDP"[a] : (a * 3) & 255; }
    void select() {
        n = bytes = 0;
        give = false;
        drive(D_MISO, NONE);
    }
    void byte() {
        bytes++;
        if (bytes == 1) cmd = in, heard.insert(in);
        else if (bytes < 5) addr = (addr << 8 | in) & 0xFFFFFF;
        if (cmd == 0x9F) out = bytes < 7 ? id[bytes - 1] : 0, give = true;
        else if (cmd == 0x05) out = 0, give = true;
        else if (cmd == 0x03 && bytes >= 4) out = cell(addr++), give = true;
        else if (cmd == 0x5A && bytes >= 5) out = table(addr++), give = true;
    }
    void clock(int v) {
        if (lost < 6) {
            lost++;
            return;
        }
        if (level(P_flash_cs)) return;
        if (v) {
            in = in << 1 | level(P_flash_mosi);
            if (++n == 8) {
                n = 0;
                byte();
            }
        } else if (give) {
            drive(D_MISO, out >> 7);
            out <<= 1;
        }
    }
};
static Flash flash;

// ---- management port of an ethernet part, clause 22 at address 1
struct Phy {
    int ones = 0, n = 0;
    uint32_t in = 0;
    uint16_t reg[32] = {0x3100, 0x7849, 0x2000, 0x5C90, 0x01E1};
    bool on = false, mine = false, read = false;
    void clock() {
        if (!level(P_phy_rst_n)) {
            on = false;
            ones = 0;
            drive(D_MDIO, NONE);
            return;
        }
        int v = level(P_phy_mdio);
        if (!on) {
            if (v) ones++;
            else {
                if (ones >= 32) on = true, n = 1, in = 0, mine = false;
                ones = 0;
            }
            return;
        }
        in = in << 1 | (uint32_t)v;
        n++;
        if (n == 14) {
            read = (in >> 10 & 3) == 2;
            mine = (in >> 5 & 31) == 1;
            in &= 31;
            r = in;
        }
        if (mine && read && n >= 14) {
            if (n == 15) drive(D_MDIO, 0);
            if (n >= 16 && n < 32) drive(D_MDIO, reg[r] >> (31 - n) & 1);
            if (n == 32) drive(D_MDIO, NONE);
        }
        if (n == 32) {
            if (mine && !read) reg[r] = in & 0xFFFF;
            on = false;
            ones = 0;
        }
    }
    int r = 0;
};
static Phy phy;

// ---- a ps/2 keyboard, makes each clock pulse and answers each byte of its host
struct Keyboard {
    enum { REST, HELD, GIVE, GIVEN, LIFT, TAKE, TAKEN, READ, THANK, THANKED };
    int us = 0, state = REST, n = 0;  // us is clocks of a microsecond, 0 on a board with no keyboard
    uint64_t due = 0, since = 0;
    uint32_t bits = 0;
    bool lights = false;
    std::deque<uint8_t> out;

    static uint32_t odd(uint32_t v) { return __builtin_popcount(v) % 2 ^ 1; }
    void clk(int v) { drive(D_KEYS, v ? NONE : 0); }
    void data(int v) { drive(D_KEYS + 1, v ? NONE : 0); }
    void next(int s, int t) { state = s, due = now + (uint64_t)(t * us); }
    void rest(int s = REST) { state = s, since = now; }
    void answer() {  // echo, and thanks for all other bytes
        uint32_t v = bits & 255;
        bool good = bits >> 8 == (2 | odd(v));
        out.push_back(!good ? 0xFE : v == 0xEE && !lights ? 0xEE : 0xFA);
        lights = good && v == 0xED && !lights;
    }
    void step() {
        if (!us || now < due) return;
        int c = level(D_KEYS), d = level(D_KEYS + 1);
        switch (state) {
        case REST:
            if (!c) rest(HELD);
            else if (!out.empty() && now - since > (uint64_t)(60 * us)) {
                bits = out.front() << 1 | odd(out.front()) << 9 | 1 << 10;
                n = 0;
                state = GIVE;
            }
            break;
        case HELD:  // a host asks to send with 100 us of low clock, then low data
            if (!c) break;
            if (d || now - since < (uint64_t)(100 * us)) rest();
            else {
                out.clear();
                bits = n = 0;
                next(TAKE, 40);
            }
            break;
        case GIVE:
            if (!c) {
                data(1);
                rest(HELD);
                break;
            }
            data(bits >> n & 1);
            next(GIVEN, 10);
            break;
        case GIVEN:
            clk(0);
            next(LIFT, 40);
            break;
        case LIFT:
            clk(1);
            if (++n < 11) next(GIVE, 30);
            else {
                out.pop_front();
                rest();
            }
            break;
        case TAKE:
            clk(0);
            next(TAKEN, 40);
            break;
        case TAKEN:
            clk(1);
            next(READ, 5);
            break;
        case READ:
            bits |= (uint32_t)d << n;
            if (++n == 10) data(0);
            next(n < 10 ? TAKE : THANK, 35);
            break;
        case THANK:
            clk(0);
            next(THANKED, 40);
            break;
        case THANKED:
            clk(1);
            data(1);
            answer();
            rest();
        }
    }
};
static Keyboard keys;

// ---- pins of a raspberry pi
static char mode[28];
static int latch[28];
static bool watch = false;
static vector<std::pair<uint64_t, uint32_t>> seen;

static uint32_t gpio() {
    uint32_t v = 0;
    for (int g = 0; g < 28; g++)
        if (net_of[D_GPIO + g] < 0 || level(D_GPIO + g)) v |= 1u << g;
    return v;
}
static void pin(int g) {
    int v = mode[g] == 'o' ? latch[g] : NONE;
    if (mode[g] == 'a') v = g == 7 || g == 8 ? 1 : g == 10 || g == 11 ? 0 : NONE;
    drive(D_GPIO + g, v);
}

static void moved(int n, int v) {
    if (n == at(P_flash_cs)) flash.select();
    if (n == at(P_flash_clk)) flash.clock(v);
    if (n == at(P_phy_mdc) && v) phy.clock();
    if (watch) {
        uint32_t g = gpio();
        if (seen.empty() || seen.back().second != g) seen.push_back({now, g});
    }
}

// ---- time
static uint32_t old_out[3], old_t[3];
#ifdef SECOND  // edges of a second clock, and of ours meanwhile
static const int EDGES[2] = {SECOND};
static int due = 0;
#endif
static void step() {
    pc.step();
    keys.step();
    top->clk = top->clk50 = 1;
#ifdef SECOND
    top->clkb = 0;
#endif
    top->eval();
    top->clk = top->clk50 = 0;
#ifdef SECOND
    due += EDGES[0];
    if (due >= EDGES[1]) due -= EDGES[1], top->clkb = 1;
#endif
    top->eval();
    now++;
    for (int p : falls) feel(p, level(p));
    falls.clear();
    for (size_t i = 0; i < moves.size();)
        if (moves[i].t <= now) {
            feel(moves[i].pad, moves[i].level);
            moves.erase(moves.begin() + i);
        } else i++;
    if (every && moves.empty() && !luck(every * 300)) {
        int p = P_spare + luck(2);
        if (level(p) && nets[net_of[p]].slow) pulse(p, 1, 0);
    }
    for (int w = 0; w < 3; w++) {
        uint32_t o = top->pad_out[w], t = top->pad_t[w];
        uint32_t d = (o ^ old_out[w]) | (t ^ old_t[w]);
        old_out[w] = o;
        old_t[w] = t;
        while (d) {
            int b = __builtin_ctz(d);
            d &= d - 1;
            if (32 * w + b < PADS) drive(32 * w + b, t >> b & 1 ? NONE : (int)(o >> b & 1));
        }
    }
}
static void run(uint64_t n) {
    while (n--) step();
}

// ---- a computer at far end of a low speed usb cable, in packets
enum { J, K, ZERO, OFF };
static void usb_line(int s, int clocks) {
    drive(D_USB, s == OFF ? NONE : s == K);
    drive(D_USB + 1, s == OFF ? NONE : s == J);
    run(clocks);
}
static int usb_state() { return level(D_USB) ? K : level(D_USB + 1) ? J : ZERO; }
static void usb_say(const vector<uint8_t>& body, int bit) {
    int at = J, ones = 0;
    auto send = [&](int b) {
        if (!b) at = at == J ? K : J;
        usb_line(at, bit);
    };
    for (size_t i = 0; i < 8 * (body.size() + 1); i++) {
        int b = i < 8 ? i == 7 : body[i / 8 - 1] >> i % 8 & 1;
        send(b);
        ones = b ? ones + 1 : 0;
        if (ones == 6) send(ones = 0);
    }
    usb_line(ZERO, 2 * bit);
    usb_line(J, bit);
    usb_line(OFF, 0);
}
static vector<uint8_t> usb_hear(int bit) {  // nothing if no whole packet starts within 18 bits
    vector<int> bits;
    uint64_t begin = now;
    while (usb_state() != K)
        if (now - begin > (uint64_t)(18 * bit)) return {};
        else step();
    for (int s = K; s != ZERO;) {
        uint64_t t = now;
        while (usb_state() == s)
            if (now - t > (uint64_t)(9 * bit)) return {};
            else step();
        s = usb_state();
        int n = (int)((now - t + bit / 2) / bit);
        for (int i = 0; i < n; i++) bits.push_back(i > 0);
    }
    while (usb_state() != J) step();
    run(2 * bit);
    vector<int> out;
    int ones = 0;
    for (int b : bits) {
        if (ones < 6) out.push_back(b);
        else if (b) return {};
        ones = b ? ones + 1 : 0;
    }
    vector<uint8_t> v(out.size() / 8);
    for (size_t i = 0; i < 8 * v.size(); i++) v[i / 8] |= out[i] << i % 8;
    if (out.size() % 8 || v.size() < 2 || v[0] != 0x80) return {};
    v.erase(v.begin());
    return v;
}

// ---- buses of a raspberry pi, in half clocks
static uint8_t spi_byte(uint8_t b, int half, int md) {
    int cpol = md >> 1, cpha = md & 1;
    uint8_t in = 0;
    for (int i = 7; i >= 0; i--) {
        if (cpha) drive(D_GPIO + 11, 1 - cpol);
        drive(D_GPIO + 10, b >> i & 1);
        run(half);
        in = in << 1 | level(D_GPIO + 9);
        drive(D_GPIO + 11, cpha ? cpol : 1 - cpol);
        run(half);
        if (!cpha) drive(D_GPIO + 11, cpol);
    }
    return in;
}
static int d_sda = D_GPIO + 2, d_scl = D_GPIO + 3;
static void scl(int v, int half) {
    drive(d_scl, v ? NONE : 0);
    for (int i = 0; v && !level(d_scl) && i < 30000; i++) step();
    run(half);
}
static int i2c_bit(int v, int half) {
    drive(d_sda, v ? NONE : 0);
    run(half / 2);
    scl(1, half);
    int got = level(d_sda);
    scl(0, half - half / 2);
    return got;
}

// ---- hex and commands
static string hex(const vector<uint8_t>& v) {
    static const char* d = "0123456789abcdef";
    string s;
    for (uint8_t b : v) {
        s += d[b >> 4];
        s += d[b & 15];
    }
    return s.empty() ? "-" : s;
}
static vector<uint8_t> unhex(const string& s) {
    vector<uint8_t> v;
    for (size_t i = 0; i + 1 < s.size(); i += 2) v.push_back(strtol(s.substr(i, 2).c_str(), nullptr, 16));
    return v;
}

int main(int argc, char** argv) {
    Verilated::commandArgs(argc, argv);
    top = new Vboard;
    for (int d = 0; d < DRIVERS; d++) {
        net_of[d] = -1;
        value[d] = NONE;
    }
    for (int p = 0; p < PADS; p++) {
        net_of[p] = p;
        nets.push_back(Net());
        nets[p].pads = {p};
        nets[p].by = {p};
    }
    auto add = [](int d, int p) {
        if (p < 0) return;
        net_of[d] = net_of[p];
        nets[net_of[p]].by.push_back(d);
    };
    add(D_SERIAL, P_rx);
    add(D_MISO, P_flash_miso);
    add(D_MDIO, P_phy_mdio);
    add(D_KEYS, P_ps2_clk);
    add(D_KEYS + 1, P_ps2_data);
    if (P_ps2_clk >= 0) keys.us = atoi(getenv("KHZ")) / 1000;
    for (int g = 0; g < 28; g++) mode[g] = 'i', latch[g] = 0;
    for (int w = 0; w < 3; w++) {
        top->pad_in[w] = ~0u;
        old_out[w] = 0;
        old_t[w] = ~0u;
    }
    top->locked = 0;

    string line;
    while (std::getline(std::cin, line)) {
        std::istringstream in(line);
        string cmd, out = "ok";
        in >> cmd;
        if (cmd == "join") {  // two pads on one wire
            int a, b;
            in >> a >> b;
            int na = net_of[a], nb = net_of[b];
            if (na != nb) {
                for (int p : nets[nb].pads) nets[na].pads.push_back(p);
                for (int d : nets[nb].by) nets[na].by.push_back(d), net_of[d] = na;
                nets[nb] = Net();
            }
        } else if (cmd == "gpio") {
            int g, p;
            in >> g >> p;
            add(D_GPIO + g, p);
        } else if (cmd == "spikes") {
            in >> every;
        } else if (cmd == "soon") {
            in >> soon;
        } else if (cmd == "go") {
            top->locked = 1;
            run(4);
            top->locked = 0;
            run(20);
            top->locked = 1;
            run(200);
        } else if (cmd == "tx") {
            string h;
            in >> h;
            for (uint8_t b : unhex(h)) pc.out.push_back(b);
        } else if (cmd == "rx") {
            size_t n;
            uint64_t wait, idle = 0;
            in >> n >> wait;
            size_t had = pc.in.size();
            while (pc.in.size() < n && idle < wait) {
                step();
                idle = pc.in.size() != had || pc.left || !pc.out.empty() ? 0 : idle + 1;
                had = pc.in.size();
            }
            vector<uint8_t> v;
            while (v.size() < n && !pc.in.empty()) v.push_back(pc.in.front()), pc.in.pop_front();
            out = hex(v);
        } else if (cmd == "drain") {
            while (pc.left || !pc.out.empty()) step();
        } else if (cmd == "set") {
            in >> pc.bit >> pc.bits >> pc.parity >> pc.stop;
            pc.got = -1;
        } else if (cmd == "run") {
            uint64_t n;
            in >> n;
            run(n);
        } else if (cmd == "time") {
            out = std::to_string(now);
        } else if (cmd == "mode") {
            int g;
            char m;
            in >> g >> m;
            mode[g] = m;
            pin(g);
            run(3);
        } else if (cmd == "put") {
            int g, v;
            in >> g >> v;
            latch[g] = v;
            pin(g);
            run(3);
        } else if (cmd == "get") {
            run(3);
            out = std::to_string(gpio());
        } else if (cmd == "spi") {
            int ce, half, md;
            string h;
            in >> ce >> half >> md >> h;
            drive(D_GPIO + 11, md >> 1);
            run(half);
            drive(D_GPIO + (ce ? 7 : 8), 0);
            run(half);
            vector<uint8_t> v;
            for (uint8_t b : unhex(h)) v.push_back(spi_byte(b, half, md));
            run(half);
            drive(D_GPIO + (ce ? 7 : 8), 1);
            run(4 * half);
            out = hex(v);
        } else if (cmd == "i2c") {  // S start, P stop, two hex digits write, r read, n read last
            int half;
            in >> d_sda >> d_scl >> half;
            d_sda += D_GPIO;
            d_scl += D_GPIO;
            string t;
            out = "";
            while (in >> t) {
                if (t == "S") {
                    drive(d_sda, NONE);
                    run(half / 2);
                    scl(1, half);
                    drive(d_sda, 0);
                    run(half);
                    scl(0, half / 2);
                    out += " S";
                } else if (t == "P") {
                    drive(d_sda, 0);
                    run(half / 2);
                    scl(1, half);
                    drive(d_sda, NONE);
                    run(2 * half);
                    out += " P";
                } else if (t == "r" || t == "n") {
                    int v = 0;
                    for (int i = 0; i < 8; i++) v = v << 1 | i2c_bit(1, half);
                    i2c_bit(t == "n", half);
                    out += " " + hex({(uint8_t)v});
                } else {
                    int v = strtol(t.c_str(), nullptr, 16);
                    for (int i = 7; i >= 0; i--) i2c_bit(v >> i & 1, half);
                    out += i2c_bit(1, half) ? " n" : " a";
                }
            }
        } else if (cmd == "usb") {  // pads of d+, d- and of a resistor to d-
            in >> usb_plus >> usb_minus >> usb_pull;
            add(D_USB, usb_plus);
            add(D_USB + 1, usb_minus);
            settle(at(usb_plus));
            settle(at(usb_minus));
        } else if (cmd == "line") {  // both usb wires low, or free with 3
            int s, clocks;
            in >> s >> clocks;
            usb_line(s, clocks);
            out = std::to_string(usb_state());
        } else if (cmd == "say") {
            int bit;
            string h;
            in >> bit >> h;
            usb_say(unhex(h), bit);
        } else if (cmd == "hear") {
            int bit;
            in >> bit;
            out = hex(usb_hear(bit));
        } else if (cmd == "watch") {
            seen.clear();
            watch = true;
            seen.push_back({now, gpio()});
        } else if (cmd == "seen") {
            watch = false;
            out = "";
            for (auto& s : seen) out += std::to_string(s.first) + ":" + std::to_string(s.second) + " ";
        } else if (cmd == "flash") {
            out = hex(vector<uint8_t>(flash.heard.begin(), flash.heard.end()));
            flash.heard.clear();
        } else if (cmd == "lamps") {
            int v = 0;
            for (int i = 0; i < 4; i++) v |= level(P_led + i) << i;
            out = std::to_string(v);
        } else if (cmd == "faults") {
            out = std::to_string(fights) + " " + std::to_string(longest) + " " + (where.empty() ? "-" : where) + " " +
                  std::to_string(pc.bad);
        } else out = "unknown " + cmd;
        std::cout << out << std::endl;
    }
    top->final();
    delete top;
    return 0;
}
