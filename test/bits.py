# SPDX-License-Identifier: Apache-2.0
"""bit order and crc as standards draw them, on lists of bits in wire order"""


def to_bits(data):
    return [b >> i & 1 for b in data for i in range(8)]


def to_bytes(bits):
    return [sum(bits[i + k] << k for k in range(8)) for i in range(0, len(bits) - 7, 8)]


def crc(bits, poly, n):
    """high bit first long division from all ones, remainder inverted"""
    r = (1 << n) - 1
    for b in bits:
        top = r >> (n - 1) & 1 ^ b
        r = r << 1 & (1 << n) - 1
        if top:
            r ^= poly
    return [r >> i & 1 ^ 1 for i in range(n - 1, -1, -1)]
