"""gets handwritten digits of four public sets and drawings which are no digit, each as points and as lines between two of them

MNIST, Yann LeCun, Corinna Cortes, Christopher Burges, CC BY-SA 3.0
    pictures, so lines follow middles of their strokes
Pen-Based Recognition of Handwritten Digits, E. Alpaydin, F. Alimoglu, UCI, CC BY 4.0
UJI Pen Characters 2, F. Prat, M. J. Castro, D. Llorens, A. Marzal, J. M. Vilar, UCI, CC BY 4.0
HWRT database of handwritten symbols, Martin Thoma and Daniel Kirsch, ODbL 1.0
    drawn by visitors of two websites
Quick, Draw! dataset, Google, CC BY 4.0
    doodles of players
"""

import csv
import gzip
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import urllib.parse
import urllib.request
import zipfile
from collections import Counter
from multiprocessing import Pool

import numpy as np

MNIST = "https://ossci-datasets.s3.amazonaws.com/mnist/"
UCI = "https://archive.ics.uci.edu/static/public/"
PEN = UCI + "81/pen+based+recognition+of+handwritten+digits.zip"
UJI = UCI + "177/uji+pen+characters+version+2.zip"
HWRT = "https://zenodo.org/api/records/50022/files/2015-01-28-data.tar/content"
DOODLES = "https://storage.googleapis.com/quickdraw_dataset/full/simplified/"
SOME = 200  # most drawings of one symbol
# doodles to fit with, then others only to test with
FIT = """squiggle zigzag star triangle square house cat fish flower tree sun car cloud eye hand airplane bird butterfly envelope
ladder bicycle hurricane tornado snowflake mountain umbrella spider crown hexagon diamond grass ocean stairs leaf key face""".split() + ["smiley face"]
TEST = "dog apple rabbit clock scissors windmill whale mushroom t-shirt bee table chair tent bowtie wheel skull octopus pizza campfire sailboat".split()


def doodles(name, some=3000):
    """first drawings of one kind, each of another player"""
    url = f"{DOODLES}{urllib.parse.quote(name)}.ndjson"
    with urllib.request.urlopen(urllib.request.Request(url, headers={"Range": "bytes=0-2500000"}), timeout=600) as f:
        lines = f.read().split(b"\n")[:-1][:some]
    return [("doodle " + name, n, *strokes([list(zip(*path)) for path in json.loads(line)["drawing"]])) for n, line in enumerate(lines)]


def get(url):
    with urllib.request.urlopen(url, timeout=600) as f:
        data = f.read()
    print(url, len(data), hashlib.sha256(data).hexdigest(), flush=True)
    return data


def strokes(paths):
    """points of all strokes, and lines as pairs of places in there, first a line of no length per stroke"""
    points, lines = [], []
    for path in paths:
        at = len(points)
        points += path
        lines += [(at + max(0, i - 1), at + i) for i in range(len(path))]
    return np.array(points, np.float32).reshape(-1, 2), np.array(lines, np.int32).reshape(-1, 2)


def middle(picture):
    """thins a grey picture to lines one dot wide, in quarters of a dot"""
    from scipy.ndimage import zoom
    from skimage.morphology import skeletonize

    thin = skeletonize(zoom(np.pad(picture, 1).astype(np.float32), 4, order=1) > 127)
    ys, xs = np.nonzero(thin)
    place = -np.ones((thin.shape[0] + 2, thin.shape[1] + 2), np.int32)
    place[ys + 1, xs + 1] = np.arange(len(ys))
    lines = [(i, i) for i in range(len(ys))] if len(ys) == 1 else []
    for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
        other = place[ys + 1 + dy, xs + 1 + dx]
        lines += [(i, j) for i, j in enumerate(other) if j >= 0]
    return np.stack([xs, ys], 1).astype(np.float32), np.array(lines, np.int32).reshape(-1, 2)


def mnist(part):
    raw = [gzip.decompress(get(f"{MNIST}{part}-{kind}.gz")) for kind in ("images-idx3-ubyte", "labels-idx1-ubyte")]
    pictures = np.frombuffer(raw[0], np.uint8, offset=16).reshape(-1, 28, 28)
    labels = np.frombuffer(raw[1], np.uint8, offset=8)
    with Pool() as pool:
        made = pool.map(middle, list(pictures), chunksize=500)
    # no names of writers there, neighbours often have one
    return [(str(d), i // 100, *m) for i, (d, m) in enumerate(zip(labels, made))]


def pen(files, name):
    text = subprocess.run(["gzip", "-dc"], input=files.read(name), stdout=subprocess.PIPE, check=True).stdout.decode("latin-1")
    print(text[:1500], flush=True)
    out, label, paths = [], None, []
    for line in text.splitlines() + [".SEGMENT end"]:
        if line.startswith(".SEGMENT"):
            if label is not None and paths:
                out.append((label, len(out), *strokes(paths)))
            found = re.search(r'"(\d)"', line)
            label, paths = found[1] if found else None, []
        elif line.startswith(".PEN_DOWN"):
            paths.append([])
        elif re.match(r"\s*-?\d+\s+-?\d+\s*$", line) and paths:
            x, y = map(int, line.split())
            paths[-1].append((x, -y))
    return out


def uji(files):
    text = files.read(next(n for n in files.namelist() if n.endswith("ujipenchars2.txt"))).decode("utf-8")
    print(text[:1500], flush=True)
    out, label, writer, paths = [], None, None, []
    for line in text.splitlines() + ["WORD end end"]:
        parts = line.split()
        if not parts or parts[0] == "//":
            continue
        if parts[0] == "WORD":
            if label is not None and paths:
                out.append((label, writer, *strokes(paths)))
            label, writer, paths = parts[1], parts[2], []
        elif parts[0] == "POINTS":
            v = list(map(int, parts[parts.index("#") + 1:]))
            paths.append(list(zip(v[::2], v[1::2])))
    writers = sorted({w.rsplit("-", 1)[0] for _, w, *_ in out})
    return [(d, writers.index(w.rsplit("-", 1)[0]), p, s) for d, w, p, s in out], writers


def hwrt(data):
    csv.field_size_limit(1 << 30)
    out = []
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        names = tar.getnames()
        print(names, flush=True)
        files = {os.path.basename(n): n for n in names}

        def rows(name):
            f = io.TextIOWrapper(tar.extractfile(files[name]), "utf-8", newline="")
            return csv.DictReader(f, delimiter=";", quotechar="'")

        ids = {r["symbol_id"]: r["latex"] for r in rows("symbols.csv")}
        print(" ".join(sorted(ids.values())), flush=True)
        seen = Counter()
        for name in ("train-data.csv", "test-data.csv"):
            for r in rows(name):
                label = ids[r["symbol_id"]]
                seen[label] += 1
                if label not in list("0123456789") and seen[label] > SOME:
                    continue
                paths = [[(p["x"], p["y"]) for p in path] for path in json.loads(r["data"])]
                if any(paths):
                    out.append((label, int(r["user_id"]), *strokes([p for p in paths if p])))
    return out


def pack(sets):
    """one flat array for all, sizes tell where each digit starts"""
    all_ = [(n, *d) for n, digits in enumerate(sets.values()) for d in digits]
    labels = list("0123456789")
    labels += sorted({a[1] for a in all_} - set(labels))
    place = {label: n for n, label in enumerate(labels)}
    return {
        "names": np.array(list(sets)),
        "labels": np.array(labels),
        "set": np.array([a[0] for a in all_], np.uint8),
        "digit": np.array([place[a[1]] for a in all_], np.uint16),
        "writer": np.array([a[2] for a in all_], np.int32),
        "points": np.concatenate([a[3] for a in all_]),
        "lines": np.concatenate([a[4] for a in all_]),
        "point_n": np.array([len(a[3]) for a in all_], np.int32),
        "line_n": np.array([len(a[4]) for a in all_], np.int32),
    }


def main(path):
    sets = {"mnist": mnist("train"), "mnist test": mnist("t10k")}
    with zipfile.ZipFile(io.BytesIO(get(PEN))) as files:
        print(files.namelist())
        sets["pen"] = pen(files, "pendigits-orig.tra.Z")
        sets["pen test"] = pen(files, "pendigits-orig.tes.Z")
    with zipfile.ZipFile(io.BytesIO(get(UJI))) as files:
        print(files.namelist())
        sets["uji"], writers = uji(files)
        print(writers)
    sets["web"] = hwrt(get(HWRT))
    with Pool(8) as pool:
        sets["doodles"] = sum(pool.map(doodles, FIT), [])
        sets["new doodles"] = sum(pool.map(doodles, TEST), [])
    made = pack(sets)
    for n, name in enumerate(sets):
        mine = made["set"] == n
        print(name, mine.sum(), "drawings", np.bincount(made["digit"][mine], minlength=10)[:10], len(set(made["writer"][mine])), "writers",
              "points", np.percentile(made["point_n"][mine], [0, 5, 50, 95, 100]))
    np.savez(path, **made)


if __name__ == "__main__":
    main(sys.argv[1])
