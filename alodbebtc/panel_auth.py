import base64
import hmac
import os
import re
from secrets import token_urlsafe


class PanelAuth:
    username = "operator"

    def __init__(self, path):
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "w", encoding="ascii") as stream:
                stream.write(token_urlsafe(32) + "\n")
        with path.open(encoding="ascii") as stream:
            password = stream.read(129).strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", password):
            raise ValueError("Panel parola dosyası 32–128 URL güvenli karakter içermelidir")
        self.expected = base64.b64encode(f"{self.username}:{password}".encode("ascii"))

    def allows(self, header):
        scheme, separator, credentials = (header or "").partition(" ")
        if not separator or scheme.lower() != "basic":
            return False
        return hmac.compare_digest(credentials.encode("utf-8"), self.expected)
