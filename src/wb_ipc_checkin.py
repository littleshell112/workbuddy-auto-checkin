# -*- coding: utf-8 -*-
"""
WorkBuddy daily check-in via the local named-pipe IPC endpoint.

The script talks to the running WorkBuddy desktop client over its private
JSON-RPC named pipe, performs an HMAC-SHA256 mutual handshake, and calls the
daily check-in endpoints directly. No UI automation, no mouse clicks, no
screen dependency: it works while the desktop is locked or the window is
minimized.

Protocol overview:
  1. Read endpoint + ticket from ~/.workbuddy/wbipc/endpoint.json
  2. session_hello -> session_challenge -> session_prove -> session_hello_ack
  3. broker/GetPipe {"pipe": "wb.request"} -> channel id
  4. <channel>/http.fetch (POST) to:
       /v2/billing/meter/checkin-activity-status
       /v2/billing/meter/daily-checkin   (only if not checked in today)
       /v2/billing/meter/checkin-activity-status (verify)

This is an unofficial automation built on the client's local IPC interface.
The protocol may change with client updates; see README.md for details.
"""

import argparse
import base64
import hashlib
import hmac
import json
import os
import struct
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_LOG_FILE = BASE_DIR.parent / "checkin.log"

CONFIG_DIR = Path.home() / ".workbuddy"
DEFAULT_ENDPOINT_FILE = CONFIG_DIR / "wbipc" / "endpoint.json"
DEFAULT_WORKBUDDY_EXE = Path(
    os.path.expandvars(r"%LOCALAPPDATA%\Programs\WorkBuddy\WorkBuddy.exe")
)

PROTOCOL_VERSION = 1
CLIENT_ID = "workbuddy-auto-checkin"


def get_endpoint_file() -> Path:
    override = os.environ.get("WORKBUDDY_ENDPOINT_FILE")
    return Path(os.path.expandvars(override)).expanduser() if override else DEFAULT_ENDPOINT_FILE


def get_workbuddy_exe() -> Path:
    override = os.environ.get("WORKBUDDY_EXE")
    return Path(os.path.expandvars(override)).expanduser() if override else DEFAULT_WORKBUDDY_EXE


def log_msg(level: str, msg: str, log_file: Path, quiet: bool = False):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] [{level.upper()}] {msg}"
    if not quiet:
        print(line, flush=True)
    try:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def encode_transcript(role: str, protocol: int, endpoint: str,
                      client_nonce: str, server_nonce: str) -> bytes:
    role_str = "wbipc-s" if role == "server" else "wbipc-c"
    items = [role_str, str(protocol), endpoint, client_nonce, server_nonce]
    buf = bytearray()
    for s in items:
        b = s.encode("utf-8")
        buf.extend(struct.pack(">I", len(b)))
        buf.extend(b)
    return bytes(buf)


def compute_proof(ticket: str, role: str, protocol: int, endpoint: str,
                  client_nonce: str, server_nonce: str) -> str:
    raw = encode_transcript(role, protocol, endpoint, client_nonce, server_nonce)
    digest = hmac.new(ticket.encode("utf-8"), raw, hashlib.sha256).digest()
    return b64url(digest)


class WorkBuddyIPCClient:
    def __init__(self, endpoint: str, ticket: str):
        self.endpoint = endpoint
        self.ticket = ticket
        self.pipe = None
        self.channel = None
        self.req_id = 0

    def connect(self, timeout_sec: float = 8.0):
        start = time.time()
        last_err = None
        while time.time() - start < timeout_sec:
            try:
                self.pipe = open(self.endpoint, "r+b", buffering=0)
                break
            except Exception as e:
                last_err = e
                time.sleep(0.5)
        if not self.pipe:
            raise RuntimeError(f"Cannot open WorkBuddy pipe {self.endpoint}: {last_err}")

        ticket_id = hashlib.sha256(self.ticket.encode("utf-8")).hexdigest()[:16]
        client_nonce = b64url(os.urandom(16))

        hello_frame = {
            "type": "session_hello",
            "protocol_min": 1,
            "protocol_max": PROTOCOL_VERSION,
            "client_nonce": client_nonce,
            "ticket_id": ticket_id,
            "client": {
                "kind": "cli",
                "id": CLIENT_ID,
                "version": "1.0.0",
            },
        }
        self.send_frame(hello_frame)

        challenge = self.recv_frame()
        if challenge.get("type") != "session_challenge":
            raise RuntimeError(f"Unexpected handshake frame: {challenge}")

        server_nonce = challenge["server_nonce"]
        server_proof = challenge["server_proof"]
        expected_sp = compute_proof(
            self.ticket, "server", PROTOCOL_VERSION,
            self.endpoint, client_nonce, server_nonce,
        )
        if not hmac.compare_digest(expected_sp, server_proof):
            raise RuntimeError("Server proof verification failed")

        client_proof = compute_proof(
            self.ticket, "client", PROTOCOL_VERSION,
            self.endpoint, client_nonce, server_nonce,
        )
        self.send_frame({"type": "session_prove", "client_proof": client_proof})

        ack = self.recv_frame()
        if ack.get("type") != "session_hello_ack":
            raise RuntimeError(f"Handshake not acknowledged: {ack}")

        pipe_res = self.call_rpc("broker/GetPipe", {"pipe": "wb.request"})
        self.channel = pipe_res.get("channel")
        if not self.channel:
            raise RuntimeError(f"Cannot acquire wb.request channel: {pipe_res}")

    def send_frame(self, data: dict):
        self.pipe.write((json.dumps(data) + "\n").encode("utf-8"))

    def recv_frame(self) -> dict:
        line = self.pipe.readline()
        if not line:
            raise RuntimeError("Pipe closed unexpectedly")
        return json.loads(line.decode("utf-8").strip())

    def call_rpc(self, method: str, params: dict, mode: str = None) -> dict:
        self.req_id += 1
        req = {
            "jsonrpc": "2.0",
            "id": self.req_id,
            "method": method,
            "params": params,
        }
        if mode:
            req["mode"] = mode
        self.send_frame(req)
        resp = self.recv_frame()
        if "error" in resp:
            raise RuntimeError(f"RPC error [{method}]: {resp['error']}")
        return resp.get("result", {})

    def fetch_api(self, method: str, path: str, body: dict = None) -> dict:
        params = {"method": method.upper(), "path": path}
        if body is not None:
            raw = json.dumps(body).encode("utf-8")
            params["body_b64"] = base64.b64encode(raw).decode("ascii")
        res = self.call_rpc(f"{self.channel}/http.fetch", params, mode="call")
        status = res.get("status")
        body_b64 = res.get("body_b64")
        if not body_b64:
            return {"status": status, "data": None}
        body_text = base64.b64decode(body_b64).decode("utf-8", errors="ignore")
        try:
            return {"status": status, "data": json.loads(body_text)}
        except Exception:
            return {"status": status, "raw": body_text}

    def close(self):
        if self.pipe:
            try:
                self.pipe.close()
            except Exception:
                pass
            self.pipe = None


def ensure_endpoint(endpoint_file: Path, launch_timeout: int,
                    allow_launch: bool, log_file: Path, quiet: bool) -> bool:
    if endpoint_file.exists():
        return True
    if not allow_launch:
        log_msg("ERROR", f"Endpoint not found: {endpoint_file}", log_file, quiet)
        return False

    wb_exe = get_workbuddy_exe()
    log_msg("INFO", "WorkBuddy IPC endpoint not found, launching client...", log_file, quiet)
    if not wb_exe.exists():
        log_msg("ERROR", f"WorkBuddy executable not found: {wb_exe}", log_file, quiet)
        return False

    subprocess.Popen([str(wb_exe)])
    start = time.time()
    while time.time() - start < launch_timeout:
        if endpoint_file.exists():
            log_msg("INFO", "WorkBuddy client is ready.", log_file, quiet)
            time.sleep(2.0)  # allow internal RPC services to register
            return True
        time.sleep(1.0)

    log_msg("ERROR", f"Timed out ({launch_timeout}s) waiting for {endpoint_file}", log_file, quiet)
    return False


def do_checkin(log_file: Path, quiet: bool, connect_timeout: int,
               launch_timeout: int, allow_launch: bool) -> bool:
    log_msg("INFO", "=== WorkBuddy daily check-in started (native IPC) ===", log_file, quiet)
    endpoint_file = get_endpoint_file()

    if not ensure_endpoint(endpoint_file, launch_timeout, allow_launch, log_file, quiet):
        return False

    try:
        with open(endpoint_file, "r", encoding="utf-8") as f:
            meta = json.load(f)
    except Exception as e:
        log_msg("ERROR", f"Failed to read endpoint file: {e}", log_file, quiet)
        return False

    endpoint = meta.get("endpoint")
    ticket = meta.get("ticket")
    if not endpoint or not ticket:
        log_msg("ERROR", f"Incomplete endpoint metadata: {endpoint_file}", log_file, quiet)
        return False

    client = WorkBuddyIPCClient(endpoint, ticket)
    try:
        log_msg("INFO", "Opening named pipe and performing mutual handshake...", log_file, quiet)
        client.connect(timeout_sec=connect_timeout)
        log_msg("INFO", "Handshake succeeded, RPC channel ready.", log_file, quiet)

        status_resp = client.fetch_api("POST", "/v2/billing/meter/checkin-activity-status")
        status_data = status_resp.get("data", {}).get("data", {})
        today_checked = status_data.get("today_checked_in", False)
        streak_days = status_data.get("streak_days", 0)
        total_credits = status_data.get("total_credits", 0)
        daily_credit = status_data.get("daily_credit", 100)

        log_msg("INFO",
                f"Status: streak={streak_days}d, total_credits={total_credits}, "
                f"today_checked_in={today_checked}", log_file, quiet)

        if today_checked:
            log_msg("INFO", "Already checked in today, nothing to claim.", log_file, quiet)
            return True

        log_msg("INFO", f"Not checked in yet, claiming (expected +{daily_credit})...", log_file, quiet)
        claim_resp = client.fetch_api("POST", "/v2/billing/meter/daily-checkin")
        claim_json = claim_resp.get("data", {})
        claim_code = claim_json.get("code")
        if claim_code == 0:
            claim_info = claim_json.get("data", {})
            got_credit = claim_info.get("credit", daily_credit)
            new_streak = claim_info.get("streak_days", streak_days + 1)
            log_msg("INFO", f"Claim succeeded: +{got_credit} credits, streak={new_streak}d",
                    log_file, quiet)
        else:
            log_msg("WARN", f"Unexpected check-in response: {claim_json}", log_file, quiet)

        verify_resp = client.fetch_api("POST", "/v2/billing/meter/checkin-activity-status")
        verify_data = verify_resp.get("data", {}).get("data", {})
        final_checked = verify_data.get("today_checked_in", False)
        if final_checked:
            log_msg("INFO",
                    f"Verified: streak={verify_data.get('streak_days')}d, "
                    f"total_credits={verify_data.get('total_credits')}", log_file, quiet)
            return True
        log_msg("ERROR", f"Verification failed, still unchecked: {verify_data}", log_file, quiet)
        return False

    except Exception as e:
        log_msg("ERROR", f"Check-in failed: {e}", log_file, quiet)
        return False
    finally:
        client.close()


def main():
    parser = argparse.ArgumentParser(description="WorkBuddy daily check-in via native IPC")
    parser.add_argument("--silent", "--quiet", dest="quiet", action="store_true",
                        help="Write to log file only, no stdout")
    parser.add_argument("--log-file", type=Path, default=DEFAULT_LOG_FILE,
                        help=f"Log file path (default: {DEFAULT_LOG_FILE})")
    parser.add_argument("--endpoint-file", type=Path, default=None,
                        help="Override ~/.workbuddy/wbipc/endpoint.json")
    parser.add_argument("--workbuddy-exe", type=Path, default=None,
                        help="Override the default WorkBuddy.exe path (LOCALAPPDATA)")
    parser.add_argument("--no-launch", action="store_true",
                        help="Do not launch WorkBuddy if the IPC endpoint is missing")
    parser.add_argument("--connect-timeout", type=int, default=8,
                        help="Seconds to wait for the named pipe (default: 8)")
    parser.add_argument("--launch-timeout", type=int, default=25,
                        help="Seconds to wait for client startup (default: 25)")
    args = parser.parse_args()

    if args.endpoint_file:
        os.environ["WORKBUDDY_ENDPOINT_FILE"] = str(args.endpoint_file)
    if args.workbuddy_exe:
        os.environ["WORKBUDDY_EXE"] = str(args.workbuddy_exe)

    if sys.platform != "win32":
        print("ERROR: Named-pipe IPC is Windows-only.", file=sys.stderr)
        sys.exit(1)

    ok = do_checkin(
        log_file=args.log_file,
        quiet=args.quiet,
        connect_timeout=args.connect_timeout,
        launch_timeout=args.launch_timeout,
        allow_launch=not args.no_launch,
    )
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
