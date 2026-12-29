# SPDX-License-Identifier: Apache-2.0
"""runs a command of this computer, and ends one which hangs"""

import subprocess


def tool(words, limit=20, root=False, data=None, **more):
    """a command's code and output, with None as its code if it is missing or does not end in time"""
    words = [*(["sudo", "-n"] if root else []), *map(str, words)]
    more = {"stderr": subprocess.STDOUT, **more}
    try:
        p = subprocess.Popen(words, stdin=subprocess.DEVNULL if data is None else subprocess.PIPE,
                             stdout=subprocess.PIPE, **more)
    except FileNotFoundError:
        return None, b"no such command"
    try:
        out = p.communicate(data, limit)[0]
        return p.returncode, out
    except subprocess.TimeoutExpired:
        stop(p)
        return None, f"no end within {limit} s".encode()
    except BaseException:           # a signal, or time of a whole check ran out
        stop(p)
        raise


def stop(p):
    """ends a command, and leaves one alone which linux itself holds"""
    try:
        p.terminate()
    except PermissionError:         # it runs as root
        subprocess.Popen(["sudo", "-n", "kill", str(p.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        p.wait(2)
    except subprocess.TimeoutExpired:
        pass
