// SPDX-License-Identifier: Apache-2.0
// a board without its slow serial line, for thousands of cases, steered over stdin
//
// each task is six numbers of 32 bits, bytes to send, bytes to get back, where its words begin among these or 0,
// clocks to go on once two words came or 0 for no such end, clocks a rise needs through both real pads in bits 0 and 1
// and a fall in bits 2 and 3, or bit 4 if each edge there needs none or one by chance, and changes of pins 40 to 43
// then come all bytes to send, and those not taken by our bridge until an answer is whole stay for a next task
// last are two numbers for each change, a clock since our player began and four levels from then on
// each answer is a number of bytes, a clock at which our player began, these bytes, and a clock for each of these
// with LINE in its environment bytes reach our bridge one after another in 600 clocks each, as at 1 mbaud,
// and all ends if one finds 2,000 others which wait there
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <vector>

#include "Vfast.h"
#include "verilated.h"

static Vfast* top;
static uint64_t now = 0;

static void step() {
    top->clk = 1;
    top->eval();
    top->clk = 0;
    top->eval();
    now++;
}

static void restart() {
    top->in_v = 0;
    top->rst_n = 0;
    for (int i = 0; i < 4; i++) step();
    top->rst_n = 1;
    for (int i = 0; i < 40; i++) step();
}

int main(int argc, char** argv) {
    Verilated::commandArgs(argc, argv);
    top = new Vfast;
    top->own = 15;
    restart();
    const bool line = getenv("LINE");
    uint64_t due = 0;  // clock at which a byte on this line is through, or 0 while none is on its way
    uint32_t task[6], sent = 0, chance = 1;
    std::vector<uint8_t> in, out;
    std::vector<uint32_t> at;
    std::vector<uint32_t> own;
    while (fread(task, 4, 6, stdin) == 6) {
        const uint32_t n = task[0], want = task[1], words = task[2], stop = task[3];
        in.erase(in.begin(), in.begin() + sent);
        sent = 0;
        const size_t old = in.size();
        in.resize(old + n);
        if (fread(in.data() + old, 1, n, stdin) != n) return 1;
        own.resize(2 * task[5]);
        if (fread(own.data(), 4, own.size(), stdin) != own.size()) return 1;
        size_t next = 0;
        if (!own.empty()) top->own = 15;
        top->late_rise = task[4] & 3;
        top->late_fall = task[4] >> 2 & 3;
        out.clear();
        at.clear();
        uint32_t came = 0, went = 0;
        bool played = true;
        const uint64_t begin = now;
        uint64_t end = 0, last = now;
        while (out.size() < want && now - last < 50000000) {
            top->in_v = sent < in.size() && top->ready;
            if (line && sent < in.size()) {
                if (!due) due = now + 600;
                if (now >= due && !top->ready) return fputs("our bridge has no room for a byte\n", stderr), 1;
                top->in_v = now >= due;
            }
            if (top->in_v) {
                top->in = in[sent++];
                due = sent < in.size() ? now + 600 : 0;
            }
            if (task[4] & 16) {
                chance ^= chance << 13, chance ^= chance >> 17, chance ^= chance << 5;
                top->late_rise = chance >> 7 & 3;
                top->late_fall = chance >> 9 & 3;
            }
            if (went && next < own.size() && now - begin - went >= own[next]) {
                top->own = own[next + 1];
                next += 2;
            }
            step();
            if (top->plays && !played) went = now - begin;
            played = top->plays;
            if (top->out_v) {
                const uint32_t i = out.size();
                if (words && i >= words && (i - words) % 3 == 0) came += top->out & 1;
                out.push_back(top->out);
                at.push_back(now - begin);
                last = now;
            }
            if (stop && came > 1 && !end) end = now + stop;
            if (end && now > end) break;
        }
        const uint32_t size = out.size();
        if (size < want) {
            restart();
            sent = in.size();
            due = 0;
        }
        fwrite(&size, 4, 1, stdout);
        fwrite(&went, 4, 1, stdout);
        fwrite(out.data(), 1, size, stdout);
        fwrite(at.data(), 4, size, stdout);
        fflush(stdout);
    }
    delete top;
}
