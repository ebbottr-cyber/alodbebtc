import base64
from hashlib import sha256
from struct import unpack_from
from time import time

PROGRAM = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"
DISCRIMINATOR = bytes([23, 183, 248, 55, 96, 216, 172, 96])
ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
FIELD = 2**255 - 19
EDWARDS_D = -121665 * pow(121666, -1, FIELD) % FIELD


def public_key(text):
    if not isinstance(text, str) or not 32 <= len(text) <= 44:
        raise ValueError("Invalid public key")
    value = 0
    for char in text:
        value = value * 58 + ALPHABET.index(char)
    leading = len(text) - len(text.lstrip("1"))
    result = bytes(leading) + value.to_bytes((value.bit_length() + 7) // 8, "big")
    if len(result) != 32:
        raise ValueError("Invalid public key length")
    return result


PROGRAM_BYTES = public_key(PROGRAM)


def edwards_point(encoded):
    # Solana PDAs are off the Ed25519 curve, so no private key can authorize them.
    y = int.from_bytes(encoded, "little") & (2**255 - 1)
    if y >= FIELD:
        return False
    y2 = y * y % FIELD
    denominator = (EDWARDS_D * y2 + 1) % FIELD
    if not denominator:
        return False
    x2 = (y2 - 1) * pow(denominator, -1, FIELD) % FIELD
    return pow(x2, (FIELD - 1) // 2, FIELD) in (0, 1)


def program_address(program, *seeds):
    for bump in range(255, -1, -1):
        candidate = sha256(b"".join(seeds) + bytes([bump]) + program + b"ProgramDerivedAddress").digest()
        if not edwards_point(candidate):
            return candidate
    raise ValueError("Program address could not be derived")


def matching_curve(mint, curve):
    try:
        return program_address(PROGRAM_BYTES, b"bonding-curve", public_key(mint)) == public_key(curve)
    except ValueError:
        return False


def account_bytes(account, program, discriminator, minimum_size):
    if account["owner"] != program or account["executable"] is not False:
        raise ValueError("Account owner does not match program")
    encoded, encoding = account["data"]
    if encoding != "base64" or not isinstance(encoded, str) or len(encoded) > 4096:
        raise ValueError("Unsupported account encoding")
    data = base64.b64decode(encoded, validate=True)
    if len(data) < minimum_size or data[:8] != discriminator:
        raise ValueError("Unknown account layout")
    return data


def decode_curve(account, slot, observed):
    data = account_bytes(account, PROGRAM, DISCRIMINATOR, 49)
    _, _, remaining, quote_reserve, supply, complete = unpack_from("<5QB", data, 8)
    if not supply or remaining > supply or complete not in (0, 1):
        raise ValueError("Curve reserves are inconsistent")
    return {"slot": slot, "observed": observed, "remaining_token_raw": str(remaining),
            "quote_reserve_raw": str(quote_reserve), "supply_raw": str(supply), "complete": bool(complete)}


class CurveReader:
    def __init__(self, url, request):
        self.url = url
        self.request = request
        self.last_call = 0
        self.samples = {}

    def cached(self, events):
        now = int(time())
        return {mint: self.samples[mint] for mint in events
                if mint in self.samples and 0 <= now - self.samples[mint]["observed"] <= 60}

    def read(self, events):
        now = int(time())
        if now - self.last_call < 60:
            return self.cached(events)
        candidates = [(mint, event["curve"]) for mint, event in events.items()
                      if event.get("curve") and matching_curve(mint, event["curve"])][:8]
        self.samples = {}
        if not candidates:
            return {}
        self.last_call = now
        try:
            response = self.request(self.url, payload={
                "jsonrpc": "2.0", "id": 1, "method": "getMultipleAccounts",
                "params": [[curve for _, curve in candidates], {"encoding": "base64", "commitment": "confirmed"}],
            })
            result = response["result"]
            slot = result["context"]["slot"]
            accounts = result["value"]
            if response.get("id") != 1 or type(slot) is not int or slot <= 0 or len(accounts) != len(candidates):
                return {}
        except (OSError, ValueError, TypeError, KeyError):
            return {}
        observed = int(time())
        for (mint, _), account in zip(candidates, accounts):
            try:
                self.samples[mint] = decode_curve(account, slot, observed)
            except (ValueError, TypeError, KeyError):
                continue
        return dict(self.samples)
