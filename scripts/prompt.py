"""Numbered installer prompts. Keep answers short; retry invalid choices."""
import ipaddress
import re

from machine import require


def choose(title, options, default=1):
    require(options, "No choices available")
    require(1 <= default <= len(options), "Invalid default choice")
    print(title)
    for index, option in enumerate(options, 1):
        suffix = " (default)" if index == default else ""
        print(f"  {index}) {option}{suffix}")
    while True:
        raw = input(f"Choice [{default}]: ").strip()
        if not raw:
            return default
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw)
        print(f"Enter a number from 1 to {len(options)}.")


def ask_default(label, default):
    return input(f"{label} [{default}]: ").strip() or default


def ask_matching(label, pattern, message):
    while True:
        value = input(f"{label}: ").strip()
        if re.fullmatch(pattern, value):
            return value
        print(message)


def ask_ipv4_cidr():
    while True:
        value = input("Trusted IPv4 LAN CIDR, for example 192.168.5.0/24: ").strip()
        try:
            network = ipaddress.IPv4Network(value, strict=False)
        except ValueError:
            print("Use a private network address and prefix, such as 192.168.5.0/24.")
            continue
        return str(network)


def ask_ipv6_cidr():
    while True:
        value = input("Trusted IPv6 LAN CIDR, blank to skip: ").strip()
        if not value:
            return None
        try:
            network = ipaddress.IPv6Network(value, strict=False)
        except ValueError:
            print("Use an IPv6 prefix of length 48 or longer.")
            continue
        if network.prefixlen >= 48 and not (network.is_multicast or network.is_link_local):
            return str(network)
        print("Use an IPv6 prefix of length 48 or longer.")
