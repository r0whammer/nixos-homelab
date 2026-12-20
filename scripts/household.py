"""Root-only approval at a real terminal, independent of model output."""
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
    print(json.dumps(response, indent=2))
    return response


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["list", "review", "approve", "cancel", "apply"])
    parser.add_argument("id", nargs="?", type=int)
    args = parser.parse_args()
    if os.geteuid() != 0:
        sys.exit("Run with sudo")
    if args.operation == "list":
        send(operation="list")
    else:
        if not args.id:
            parser.error("Specify a request ID")
        data = send(operation="review", id=args.id)
        if args.operation != "review":
            confirm = f"{args.operation.upper()} {args.id}"
            if data["related"]:
                confirm += " REVIEWED"
            if not sys.stdin.isatty() or input(f"Type {confirm} to proceed: ") != confirm:
                sys.exit("Cancelled")
            send(operation=args.operation, id=args.id, reviewed=[r["id"] for r in data["related"]])
