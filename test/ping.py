# SPDX-License-Identifier: Apache-2.0
"""arp and icmp echo packets, written from rfc 826, 791 and 792"""

BROADCAST = [0xFF] * 6


def checksum(b):
    total = sum(hi << 8 | lo for hi, lo in zip(b[::2], b[1::2] + [0]))
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return [~total >> 8 & 0xFF, ~total & 0xFF]


def arp(op, mac, ip, their_mac, their_ip, to=None):
    head = (to or their_mac) + mac + [0x08, 0x06]
    return head + [0, 1, 8, 0, 6, 4, 0, op] + mac + ip + their_mac + their_ip


def echo(kind, mac, ip, their_mac, their_ip, data, seq=1, ttl=64, tos=0, proto=1, flags=0x40):
    icmp = [kind, 0, 0, 0, 0x12, 0x34, seq >> 8, seq & 0xFF] + data
    icmp[2:4] = checksum(icmp)
    size = 20 + len(icmp)
    head = [0x45, tos, size >> 8, size & 0xFF, 0xAB, 0xCD, flags, 0, ttl, proto, 0, 0] + ip + their_ip
    head[10:12] = checksum(head)
    return their_mac + mac + [0x08, 0x00] + head + icmp
