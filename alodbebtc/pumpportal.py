import json
import re
from dataclasses import dataclass
from time import monotonic, time

from .config import MINT
from .markets import retry_delay

ENDPOINT = "wss://pumpportal.fun/api/data"
SUBSCRIPTIONS = ("subscribeNewToken", "subscribeMigration")
SIGNATURE = re.compile(r"[1-9A-HJ-NP-Za-km-z]{64,88}")


@dataclass(frozen=True)
class PumpEvent:
    mint: str
    kind: str
    signature: str
    seen: int
    pool: str | None
    creator: str | None
    curve: str | None


def address(value):
    return value if isinstance(value, str) and MINT.fullmatch(value) else None


def parse_event(payload, seen):
    if not isinstance(payload, dict):
        return None
    kind = payload.get("txType")
    mint = address(payload.get("mint"))
    signature = payload.get("signature")
    if (kind not in ("create", "migrate") or mint is None or not isinstance(signature, str)
            or not SIGNATURE.fullmatch(signature)):
        return None
    pool = payload.get("pool")
    pool = pool if pool in ("pump", "pump-amm", "pumpswap") else None
    return PumpEvent(mint, kind, signature, seen, pool,
                     address(payload.get("traderPublicKey")) if kind == "create" else None,
                     address(payload.get("bondingCurveKey")) if kind == "create" else None)


class PumpPortal:
    def __init__(self, record):
        self.record = record
        self.state = {"status": "Bağlantı bekleniyor", "last_event": None}

    def run(self, stop):
        try:
            from websockets.exceptions import InvalidStatus, WebSocketException
            from websockets.sync.client import connect
        except ImportError:
            self.state = {**self.state, "status": "WebSocket bağımlılığı eksik"}
            stop.wait()
            return

        attempts = 0
        while not stop.is_set():
            started = monotonic()
            retry = 0
            self.state = {**self.state, "status": "Bağlanıyor"}
            try:
                with connect(ENDPOINT, open_timeout=7, close_timeout=1, max_size=65536, max_queue=32) as socket:
                    for method in SUBSCRIPTIONS:
                        socket.send(json.dumps({"method": method}))
                    acknowledgements = set()
                    while not stop.is_set():
                        try:
                            payload = json.loads(socket.recv(timeout=4))
                        except (TimeoutError, ValueError, UnicodeError):
                            continue
                        event = parse_event(payload, int(time()))
                        if event:
                            self.record(event)
                            self.state = {"status": "Akış aktif", "last_event": event.seen}
                        elif isinstance(payload, dict):
                            message = str(payload.get("message", "")).lower()
                            if "subscribed" in message and "creation" in message:
                                acknowledgements.add("create")
                            if "subscribed" in message and "migration" in message:
                                acknowledgements.add("migrate")
                            if len(acknowledgements) == 2:
                                self.state = {**self.state, "status": "Akış aktif"}
            except InvalidStatus as error:
                code = error.response.status_code
                self.state = {**self.state, "status": f"Bağlantı HTTP {code}"}
                if code in (418, 429):
                    retry = retry_delay(error.response.headers)
            except (OSError, WebSocketException):
                self.state = {**self.state, "status": "Yeniden bağlantı bekleniyor"}
            attempts = 0 if monotonic() - started >= 30 else attempts + 1
            stop.wait(max(retry, min(60, 2 ** min(attempts, 6))))
