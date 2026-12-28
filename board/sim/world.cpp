// SPDX-License-Identifier: Apache-2.0
// everything around a board in simulation, steered over stdin, one step is one clock of our chip

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <deque>
#include <iostream>
#include <map>
#include <sstream>
#include <string>
#include <vector>

#include "Varty.h"
#include "pads.h"
#include "verilated.h"

using std::string;
using std::vector;

static Varty* top;
static uint64_t now = 0;

// ---- wires, a net holds pads of our fpga and drivers of all other parts
enum { NONE = 2 };
enum { D_SERIAL = 96, D_MISO, D_MDIO, D_GPIO = 100, DRIVERS = 140 };
struct Net {
    int level = 1;
    vector<int> pads, by;
    uint64_t fight = 0;
};
static vector<Net> nets;
static int net_of[DRIVERS], value[DRIVERS];
static uint64_t fights = 0, longest = 0;
static string where;
static void moved(int net, int level);

static int level(int d) { return nets[net_of[d]].level; }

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
    int v = lo ? 0 : 1;
    if (v == w.level) return;
    w.level = v;
    for (int p : w.pads)
        if (v) top->pad_in[p / 32] |= 1u << p % 32;
        else top->pad_in[p / 32] &= ~(1u << p % 32);
    moved(n, v);
}

static void drive(int d, int v) {
    if (value[d] == v) return;
    value[d] = v;
    if (net_of[d] >= 0) settle(net_of[d]);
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
            if (next < (double)now - 4) next = (double)now;  // bytes in a row have no gap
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
    int lost = 0, n = 0, bytes = 0;
    uint8_t in = 0, out = 0, cmd = 0;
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
        static const uint8_t id[6] = {0x01, 0x20, 0x18, 0x4D, 0x01, 0x80};
        bytes++;
        if (bytes == 1) cmd = in;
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
