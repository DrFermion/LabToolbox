"""Lightweight validation shared by interactive and command-line inputs."""
import math


def parse_channel(value):
    """An empty field means auto; names are resolved against the file metadata."""
    if value is None or not str(value).strip():
        return None
    text = str(value).strip()
    if text.lstrip("-").isdigit():
        index = int(text)
        if index < 0:
            raise ValueError("Channel index must be non-negative")
        return index
    return text


def positive_float(value):
    result = float(value)
    if not math.isfinite(result) or result <= 0:
        raise ValueError("Expected a positive finite number")
    return result


def parse_period_band(value):
    """Accept either a pair of limits or two whitespace-separated GUI entries."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    limits = value.split() if isinstance(value, str) else value
    band = tuple(positive_float(v) for v in limits)
    if len(band) != 2 or band[0] >= band[1]:
        raise ValueError("Expected two increasing period limits in nm")
    return band
