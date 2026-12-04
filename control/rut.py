import re
from urllib.parse import parse_qs, urlparse
from django.core.exceptions import ValidationError


def normalize_rut(value):
    text = str(value or "").strip().upper().replace(".", "").replace("-", "")
    if not re.fullmatch(r"\d{7,8}[0-9K]", text):
        raise ValidationError("Ingresa un RUT válido, con dígito verificador.")
    body, check = text[:-1], text[-1]
    result = 11 - sum(int(d) * (2 + i % 6) for i, d in enumerate(reversed(body))) % 11
    if check != ("0" if result == 11 else "K" if result == 10 else str(result)):
        raise ValidationError("El dígito verificador del RUT no es válido.")
    return f"{int(body)}-{check}"


def rut_from_input(value):
    value = str(value or "").strip()
    if len(value) > 2048:
        raise ValidationError("Código demasiado largo. Digita el RUT del trabajador.")
    if value.lower().startswith(("https://", "http://")):
        try:
            url = urlparse(value)
            host = (url.hostname or "").lower()
        except ValueError:
            raise ValidationError("QR no reconocido. Digita el RUT del trabajador.")
        if not (host == "registrocivil.cl" or host.endswith(".registrocivil.cl")):
            raise ValidationError("QR no reconocido. Digita el RUT del trabajador.")
        params = parse_qs(url.query)
        candidates = [v for k, values in params.items() if k.lower() in ("run", "rut") for v in values]
        if len(candidates) != 1:
            raise ValidationError("Este QR no contiene un RUT reconocible. Usa la búsqueda manual.")
        value = candidates[0]
    return normalize_rut(value)
