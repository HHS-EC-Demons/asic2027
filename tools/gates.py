#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""repeats every test our docs claim for finished gates, on any layout by its run of gds.yaml, needs gh with a login

Tests come from one branch on GitHub. This has to hold the source this layout was made from and our workflows with
their inputs host and most. It is the branch of this checkout, or the one named after `on`. A layout may come from
any other branch, and go compares both sources before it starts a test.

python3 tools/gates.py 52412428710                 # names all of them with their minutes, and starts none
python3 tools/gates.py 52412428710 go              # starts them all at once
python3 tools/gates.py 52412428710 go 8            # keeps its own runs to 8 runners, and has to stay open until all have started
python3 tools/gates.py 52412428710 go on main      # takes tests of branch main
python3 tools/gates.py 52412428710 table           # what each gave so far
python3 tools/gates.py 52412428710 go 8 flash slow # only those with these words in their names, also for a list or a table

Slow, typ and fast are corners whose delays gates take, and plain gates have none. runs/gates_52412428710.json keeps
numbers of runs, so a second go leaves alone what passed or still runs, and starts again what failed or was cancelled.
"""
import concurrent.futures
import json
import pathlib
import re
import subprocess
import sys
import time

REPO = "HHS-EC-Demons/asic2027"
CORNERS = ("slow", "typ", "fast")
# minutes on a layout with delays at our slow corner
EACH = [("test_delays", "", "", 7), ("test", "", "", 10), ("test", "", "2", 9), ("test_host test_host_random", "", "2", 67),
        ("test_flash", "flash_limits/prog=0", "", 61), ("test_flash", "flash_limits/prog=1", "", 67), ("test_flash", "flash_limits/prog=2", "", 100),
        ("test_flash", "flash_commands", "", 24), ("test_flash", "reply_times", "", 15)]
SLOW = [("test_spi", "", 8), ("test_i2c", "", 15), ("test_jtag", "", 12), ("test_swd", "", 16), ("test_ps2", "", 33), ("test_can", "", 82),
        ("test_usb", "", 59), ("test_mil1553", "", 55)]
SLOW += [("test_eth", case, m) for case, m in {
    "shared_link": 57, "both_begin": 47, "link_pulses": 40, "hears": 29, "gives_up_after_16_crashes": 23, "beside_a_frame": 21,
    "answers_arp": 18, "both_ways_at_once": 12, "sends": 10, "waits_for_a_free_wire": 10}.items()]
# our longest files by case, without delays
LONG = {"test_probe": {"jtag": 37, "swd_port|spi_flash": 42, "i2c_devices|nobody": 32, "whole_board": 36},
        "test_flash_pads": {"prog=0": 37, "prog=1": 44, "prog=2": 66}, "test_catalogue": {"onewire": 59, "catalogue.(?!onewire)": 62}}


def plan():
    """name, workflow, its inputs, runners it takes, minutes until it ends with enough of them, minutes of all of them"""
    def test(mins, sets, only="", corner="", host=""):
        words = ["host and uart" if sets == "test" else sets.replace("test_", ""), only, host and f"host={host}", corner or "plain"]
        n = len(sets.split())
        return " ".join(filter(None, words)), "test", dict(sets=sets, only=only, corner=corner, host=host), n, mins, mins * n

    def each(corner):
        return (test(mins, sets, only, corner, host) for sets, only, host, mins in EACH)

    yield from each("slow")
    yield "proof equal to source", "equal", {}, 1, 18, 18
    yield "stuck wires", "grade", {}, 5, 290, 1360              # early, since it takes longest
    yield "proof equal to hardcaml", "hardcaml", {}, 5, 46, 46
    yield from each("typ")
    yield from each("fast")
    yield from (test(mins, sets, only, "slow") for sets, only, mins in SLOW)
    yield from (test(mins, sets, only) for sets, parts in LONG.items() for only, mins in parts.items())
    yield from ((f"rates host link {c}", "bench", dict(only="host link", corner=c), 8, 18, 105) for c in CORNERS)
    yield "rates host link source", "bench", dict(only="host link", layout=""), 8, 2, 9
    yield "rates uart and spi controller slow", "bench", dict(only="uart send,uart receive,spi controller", corner="slow"), 8, 118, 688
    yield "rates spi target slow", "bench", dict(only="spi target,first answer", corner="slow"), 8, 95, 636
    yield "all others plain", "test", dict(sets=" ".join(f"-{sets}" for sets in ("test_delays", *LONG))), 141, 92, 2770


def ask(*words, tries=1):
    for left in reversed(range(tries)):
        ran = subprocess.run(["gh", *words], capture_output=True, text=True)
        if not ran.returncode:
            return ran.stdout
        if not left:
            raise RuntimeError(ran.stderr.strip()[:200])
        time.sleep(5)


def jobs(run):
    out = ask("api", f"repos/{REPO}/actions/runs/{run}/jobs?per_page=100", "--paginate", "--jq",
              '.jobs[]|select(.conclusion!="skipped")|[.id,.name,.status,(.conclusion//"")]|@tsv', tries=4)
    return [line.split("\t") for line in out.splitlines()]


def log_of(job):
    """what one job printed, and nothing when GitHub has lost it"""
    try:
        return ask("api", f"repos/{REPO}/actions/jobs/{job}/logs", tries=4)
    except RuntimeError:
        return ""


ENDED = set()


def busy(run, n):
    """runners one run uses now, and all it may take until GitHub has named its jobs"""
    if run in ENDED or ask("api", f"repos/{REPO}/actions/runs/{run}", "--jq", ".status", tries=60).strip() == "completed":
        ENDED.add(run)                                          # never asked again, GitHub counts our questions
        return 0
    mine = jobs(run)
    return n if len(mine) <= n else min(n, sum(j[2] != "completed" for j in mine))


def source(commit):
    """names of our source files in a commit, each with its hash"""
    return {tuple(line.split()) for line in ask("api", f"repos/{REPO}/contents/src?ref={commit}", "--jq", '.[]|select(.name|endswith(".v"))|.name+" "+.sha', tries=4).splitlines()}


def go(layout, todo, file, most, branch):
    """starts what has not passed yet, all at once, or with a limit large ones first and then whatever fits"""
    made = ask("api", f"repos/{REPO}/actions/runs/{layout}", "--jq", ".head_sha", tries=4).strip()
    if other := source(made) ^ source(branch):
        sys.exit(f"{branch} has another source than this layout in {', '.join(sorted({name for name, _ in other}))}, so name its branch after on")
    runs = json.loads(file.read_text()) if file.exists() else {}
    for one in todo[:]:
        if one[0] in runs:
            run = runs[one[0]][0]
            end = ask("api", f"repos/{REPO}/actions/runs/{run}", "--jq", '.conclusion//"runs"', tries=4).strip()
            if end in ("success", "runs"):
                print(one[0], "passed" if end == "success" else "still runs", "in", run, flush=True)
                todo.remove(one)
    if most:
        todo.sort(key=lambda one: one[3] > 2 and -one[5])
        if (least := max((one[3] for one in todo if one[1] in ("grade", "hardcaml")), default=0)) > most:
            sys.exit(f"some of these take {least} runners at once")
    while todo:
        free = most - sum(busy(*one) for one in runs.values())
        for one in todo[:]:
            name, flow, inputs, n, *_ = one
            inputs = {"layout": layout} | inputs
            if most and flow in ("test", "bench"):
                inputs["most"] = n = min(n, most // 2 or 1)     # so a large one leaves room for others
            if most and n > free:
                continue
            said = ask("workflow", "run", f"{flow}.yaml", "-R", REPO, "--ref", branch, *(x for k, v in inputs.items() if v for x in ("-f", f"{k}={v}")))
            runs[name] = re.search(r"runs/(\d+)", said)[1], n
            file.parent.mkdir(exist_ok=True)
            file.write_text(json.dumps(runs, indent=1))
            print(name, f"https://github.com/{REPO}/actions/runs/{runs[name][0]}", flush=True)
            todo.remove(one)
            free -= n
            time.sleep(2)
        if todo:
            time.sleep(120)


def table(todo, file):
    print("| test | passed | failed | skipped | jobs without result | run |\n|---|---|---|---|---|---|")
    runs = json.loads(file.read_text())
    for name, flow, *_ in todo:
        if name not in runs:
            continue
        run, rates, notes = runs[name][0], {}, []
        mine = jobs(run)
        ended = [j for j in mine if j[2] == "completed" and j[3] != "cancelled"]
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            logs = list(pool.map(log_of, (j[0] for j in ended)))
        count = [0, 0, 0]
        for (_, job, _, end), log in zip(ended, logs):
            sums = re.findall(r"\*\* TESTS=\d+ PASS=(\d+) FAIL=(\d+) SKIP=(\d+)", log)
            if sums:
                count = [a + int(b) for a, b in zip(count, sums[-1])]
            elif end != "success" or not log:
                notes.append(f"{job} ended with {end}" + ("" if log else " and has no log"))
            notes += [f"{case} failed" for case in re.findall(r"\*\* (\S+)\s+FAIL\s", log)]
            notes += re.findall(r"(?:LIMIT|REPLY|PROVED|HEALTHY|GRADE) .*", log)
            count[0] += log.count(" PROVED ")
            for row in re.findall(r"^\S+ ([a-z][a-z0-9 ]+,.*,\d+,[01],.*)$", log, re.M) if flow == "bench" else ():
                row = row.split(",")
                rates.setdefault((row[0], row[6]), []).append((float(row[4]), row[8] == "1"))
        for (bench, lost), tries in sorted(rates.items()):
            bad = min((rate for rate, fine in tries if not fine), default=0)
            good = max((rate for rate, _ in tries if not bad or rate < bad), default=0)
            notes.append(f"{bench} with {lost} ns lost, every try up to {good:g}" + (f", first bad one at {bad:g}" if bad else ""))
            count[0] += sum(fine for _, fine in tries)
        print(f"| {name} | {count[0]} | {count[1]} | {count[2]} | {len(mine) - len(ended)} | {run} |", *(f"    {note}" for note in notes), sep="\n", flush=True)


def main():
    layout, *words = sys.argv[1:]
    what = words.pop(0) if words and words[0] in ("go", "table") else "list"
    most = int(words.pop(0)) if what == "go" and words and words[0].isdigit() else 0
    if "on" in words:
        _, branch = words[(at := words.index("on")):at + 2]
        del words[at:at + 2]
    else:
        branch = subprocess.check_output(["git", "-C", pathlib.Path(__file__).parent, "rev-parse", "--abbrev-ref", "HEAD"], text=True).strip()
    todo = [one for one in plan() if set(words) <= set(one[0].split())]
    if not todo:
        sys.exit("no test has all of these words")
    file = pathlib.Path(__file__).parent.parent / "runs" / f"gates_{layout}.json"
    if what == "go":
        return go(layout, todo, file, most, branch)
    if what == "table":
        return table(todo, file)
    for name, _, _, n, mins, every in todo:
        print(f"{name:<50} {n:>4} runners {mins:>5} min")
    every, longest = sum(one[5] for one in todo), max(one[4] for one in todo)
    print(f"{len(todo)} runs, {every} minutes of runners, at least", " and ".join(f"{max(every / n, longest) / 60:.1f} hours on {n}" for n in (20, 8)))


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as said:
        sys.exit(f"GitHub says {said}")
