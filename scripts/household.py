"""Operator controls for shared permissions and requests."""
import argparse
import json
import os
import socket
import sys


def send(**request):
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(12)
        sock.connect("/run/household/requests.sock")
        sock.sendall(json.dumps(request).encode() + b"\n")
        response = json.loads(sock.makefile("rb").readline())
    if "error" in response:
        sys.exit(response["error"])
    if request["operation"] in ("permissions", "set"):
        print(f"{'Member':20} {'Login':20} {'Role':10} Read  Edit  Propose  Approve")
        for name, role in sorted(response.items()):
            flags = ["yes" if role[key] else "no" for key in ("read", "edit", "propose", "approve")]
            print(f"{name:20} {role['login']:20} {'room' if role['room'] else 'personal':10} "
                  f"{flags[0]:5} {flags[1]:5} {flags[2]:8} {flags[3]}")
        print("Read off blocks all shared operations. Approval always requires human confirmation.")
    else:
        print(json.dumps(response, indent=2))
    return response


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["list", "review", "approve", "cancel", "apply", "permissions", "set"])
    parser.add_argument("target", nargs="?")
    parser.add_argument("capability", nargs="?", choices=["read", "edit", "propose", "approve"])
    parser.add_argument("value", nargs="?", choices=["on", "off"])
    args = parser.parse_args()
    if os.geteuid() != 0:
        sys.exit("Run with sudo")
    if args.operation == "set":
        if not args.value:
            parser.error("set MEMBER CAPABILITY on|off")
        send(operation="set", member=args.target, capability=args.capability, enabled=args.value == "on")
    elif args.operation == "permissions":
        send(operation="permissions")
    elif args.operation == "list":
        send(operation="list")
    else:
        if not args.target or not args.target.isdigit():
            parser.error("Specify a request ID")
        args.id = int(args.target)
        data = send(operation="review", id=args.id)
        if args.operation != "review":
            confirm = f"{args.operation.upper()} {args.id}"
            if data["related"]:
                confirm += " REVIEWED"
            if not sys.stdin.isatty() or input(f"Type {confirm} to proceed: ") != confirm:
                sys.exit("Cancelled")
            send(operation=args.operation, id=args.id, reviewed=[r["id"] for r in data["related"]])
