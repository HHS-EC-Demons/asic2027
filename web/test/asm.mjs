// words and messages from asm.js must equal those of tools/asm.py
import { execFileSync, spawnSync } from "node:child_process";
import { mkdtempSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { SLOTS, assemble, listing } from "../asm.js";

const ROOT = join(import.meta.dirname, "../..");
const ASM = join(ROOT, "tools/asm.py");
let bad = 0;

function check(name, want, got) {
  if (want === got) return;
  bad += 1;
  const a = want.split("\n"), b = got.split("\n");
  const i = a.findIndex((line, n) => line !== b[n]);
  console.log(`${name} differs at output line ${i + 1}, python ${a[i]}, page ${b[i]}`);
}

// each of these files holds its own slot count
for (const f of ["src/top.v", "tools/asm.py", "test/model.py"])
  check(`slot count of ${f}`, String(SLOTS), readFileSync(join(ROOT, f), "utf8").match(/SLOTS = (\d+)/)[1]);

const files = readdirSync(join(ROOT, "programs")).filter((f) => f.endsWith(".s"));
for (const f of files) {
  const path = join(ROOT, "programs", f);
  check(f, execFileSync("python3", [ASM, path], { encoding: "utf8" }), listing(assemble(readFileSync(path, "utf8"), path)));
}

// lines no program holds, right and wrong
const LINES = ["mov x, -1", "mov x, 0b101|0x1F<<2^3", "mov x, -7/2", "mov x, -7%4", "mov x, ~5&0xff",
  "mov x, (2+3)*4", "mov x, stat", "mov t, 1", "mov x, 65536", "mov x, 07", "mov x, q7", "mov x, 3 4",
  "add x, y", "add x, y, z, p", "add x, 5, now", "rev x, y, 8", "rev x, 17", "rev x, y", "par x, y, z",
  "crc io, 8, slot1, wide", "crc io, 2", "crc io", "ld x, [my+z+3]", "ld x, 5", "ld x, [512]", "st x, [z+-1]", "ld x, [my+600]", "ld x, [my+-1]", "st pc, [z+0x7f]",
  "wire in=ui0 ck=net2 out=uo5", "wire out=uo9", "mode lsb nrzi stuff=6 same", "mode fast", "guard off",
  "guard uio3 high", "guard uio3", "dec p, 0", "dec t, 0", "jmp 511", "jmp 512", "bset stat, 4, 3",
  "blt x, 9000, 0", "blt x, -1, 0", "claim x set 3", "claim x ~ 3", "claim x", "fail", "halt", "halt 1",
  "mark net0", "mark ui1", "rewind 128", "rewind 3", "fork 12", "fork 1", "push 7, now", "push 8, x",
  "pull io, 2", "pin uio0, off", "pin uio0, up", "spawn 9", "jr x", "jr x, 300", "jr y, 1, 2", "jal y, 4", "jump 3",
  "do 8 now { p: put c0 ; p: c1 get }", "do 8 stream { q: get }", "do 3 { now: }", "do 17 { p: get }",
  "do 1 { p: get ; q: ; p: }", "do 1 { p }", "do 1 { up: get }", "do 1 { p: get get }", "do 1 { : }",
  "do 1 { p: jump }", "do 1 p: get", "do 1 { high: isout c0 ; edge: ispair dflip cz }", "a: a: halt",
  ".equ K 5+5", ".equ K L", ".word 4 1 2 70000", ".word 4 1,2 3", "two: labels: here: jmp here",
  "zero: halt", "my: halt", ".equ id 3", ".equ K 1\n.equ K 2", "K: halt\n.equ K 2",
  "clean net0, uio2, 4", "clean net0, uio2, 4\nclean net3, ui5, 2*6\nhalt", "clean net0, uio2", "clean uo0, uio2, 4",
  "clean net0, none, 4", "clean net0, tape1, 4", "clean net0, uio2, x", "clean net0, uio2, K", "clean net1, net0, 4",
  "clean net0, uio2, 4\nclean net0, uio3, 4", ".equ K 3\nx1: clean net2, uo1, K+1\njmp x1",
  ".equ K 3\nx1: clean net2, ui1, K+1\njmp x1", "_net0: clean net0, ui0, 4", "_clean: clean net0, ui0, 4",
  ".equ N 8\ndo N-1 now { p: get }", "do N { p: get }", "do stream { p: get }", "do 2+3 stream now { p: get }", "do { p: get }",
  ".equ N 5\n.program one\nl: mov x, N\njmp l\n.program two\n.equ M N+1\nl: mov x, M\njmp l", ".program one\nl: halt\n.program two\njmp l",
  "clean net0, uio2, 4\nhalt\n.program one\nclean net1, uio3, 5\nhalt\n.program two\n.word 7 l\nl: halt", ".program", ".program 5x",
  ".program one\nhalt\n.program one", ".program one\n.equ N 5\n.equ N 6", ".equ N 5\n.program one\n.equ N 6", ".program one\n.program two\nhalt",
  "xor y, h", "mov x, mode", "mov x, guard", "rewind x", "fork y", "do x { p: get }", "claim x == h", "push 1, mode", "mov x, 5+q"];
const dir = mkdtempSync(join(tmpdir(), "asm-"));
LINES.forEach((line, i) => {
  const path = join(dir, `${i}.s`);
  writeFileSync(path, `${line}\n`);
  const py = spawnSync("python3", [ASM, path], { encoding: "utf8" });
  let got;
  try {
    got = listing(assemble(`${line}\n`, path));
  } catch (e) {
    got = `assembly stopped, ${e.message}\n`;
  }
  check(line, py.stdout || py.stderr, got);
});

console.log(`${files.length} programs and ${LINES.length} single lines, ${bad} differ`);
process.exit(bad ? 1 : 0);
