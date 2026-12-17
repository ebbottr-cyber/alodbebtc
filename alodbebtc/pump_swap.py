from decimal import Decimal, InvalidOperation

from .markets import PoolTransition
from .pump_curve import ALPHABET, PROGRAM_BYTES, account_bytes, decode_curve, matching_curve, program_address, public_key

AMM = "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA"
AMM_BYTES = public_key(AMM)
POOL_DISCRIMINATOR = bytes([241, 154, 109, 4, 17, 177, 109, 188])
TOKEN_PROGRAMS = {
    "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
    "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb",
}


def address(key):
    value = int.from_bytes(key, "big")
    chars = []
    while value:
        value, remainder = divmod(value, 58)
        chars.append(ALPHABET[remainder])
    leading = len(key) - len(key.lstrip(b"\0"))
    return "1" * leading + "".join(reversed(chars))


def canonical_pool(mint, counter):
    base = public_key(mint)
    authority = program_address(PROGRAM_BYTES, b"pool-authority", base)
    return program_address(AMM_BYTES, b"pool", bytes(2), authority, base, public_key(counter))


def is_canonical_pool(mint, counter, pair):
    try:
        return public_key(pair) == canonical_pool(mint, counter)
    except ValueError:
        return False


def curve_for_mint(mint):
    return address(program_address(PROGRAM_BYTES, b"bonding-curve", public_key(mint)))


def can_follow(mint, counter, from_pair, to_pair):
    return matching_curve(mint, from_pair) and is_canonical_pool(mint, counter, to_pair)


def vaults(account, mint, counter):
    data = account_bytes(account, AMM, POOL_DISCRIMINATOR, 203)
    base = public_key(mint)
    owner = program_address(PROGRAM_BYTES, b"pool-authority", base)
    if data[9:11] != bytes(2) or data[11:43] != owner or data[43:75] != base or data[75:107] != public_key(counter):
        raise ValueError("PumpSwap pool has different assets or authority")
    return address(data[139:171]), address(data[171:203])


def vault_balance(account, mint, pair):
    parsed = account["data"]["parsed"]
    info = parsed["info"]
    if account["owner"] not in TOKEN_PROGRAMS or parsed["type"] != "account":
        raise ValueError("Unexpected vault account")
    if info["mint"] != mint or info["owner"] != pair or info["state"] != "initialized":
        raise ValueError("Vault identity mismatch")
    balance = info["tokenAmount"]
    raw, decimals = balance["amount"], balance["decimals"]
    if (not isinstance(raw, str) or not raw.isascii() or not raw.isdecimal() or len(raw) > 20
            or type(decimals) is not int or not 0 <= decimals <= 18 or int(raw) <= 0):
        raise ValueError("Vault balance not usable")
    return Decimal(raw).scaleb(-decimals)


class PumpSwap:
    def __init__(self, request):
        self.request = request

    def verify(self, quote, counter, from_pair, minimum_slot):
        if not can_follow(quote.asset, counter, from_pair, quote.pair):
            return None
        try:
            slot, (curve, pool) = self.accounts([from_pair, quote.pair], "base64", minimum_slot)
            if not decode_curve(curve, slot, quote.observed)["complete"]:
                return None
            base, settlement = vaults(pool, quote.asset, counter)
            slot, (base_vault, settlement_vault) = self.accounts([base, settlement], "jsonParsed", slot)
            balance = vault_balance(base_vault, quote.asset, quote.pair)
            vault_balance(settlement_vault, counter, quote.pair)
            return PoolTransition(from_pair, counter, slot, balance * Decimal("0.005"))
        except (OSError, ValueError, TypeError, KeyError, InvalidOperation):
            return None

    def accounts(self, addresses, encoding, minimum_slot):
        response = self.request({
            "jsonrpc": "2.0", "id": 1, "method": "getMultipleAccounts",
            "params": [addresses, {"encoding": encoding, "commitment": "confirmed", "minContextSlot": minimum_slot}],
        })
        if response.get("id") != 1 or "error" in response:
            raise ValueError("PumpSwap RPC request failed")
        result = response["result"]
        slot, values = result["context"]["slot"], result["value"]
        if (type(slot) is not int or slot < minimum_slot or not isinstance(values, list)
                or len(values) != len(addresses) or not all(isinstance(value, dict) for value in values)):
            raise ValueError("PumpSwap account data incomplete or stale")
        return slot, values
