"""Mise en forme des messages du backend pour le terminal (fonctions pures, testées sans réseau)."""
from datetime import datetime, timezone, tzinfo

NON_RECONNU = "signe non reconnu"
RESET, BOLD, DIM, RED, GREEN, YELLOW, CYAN = "\x1b[0m", "\x1b[1m", "\x1b[2m", "\x1b[31m", "\x1b[32m", \
    "\x1b[33m", "\x1b[36m"


def _paint(text: str, code: str, color: bool) -> str:
    return f"{code}{text}{RESET}" if color else text


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _clock(value: str, tz: tzinfo | None) -> str:
    return _parse(value).astimezone(tz).strftime("%H:%M:%S")


def _pct(p: float) -> str:
    return f"{round(p * 100)} %"


def _translation(d: dict, now: datetime | None, tz: tzinfo | None, color: bool) -> str:
    top, ok = d["top"], d.get("recognized", True)
    head = _paint(top["label"], BOLD + GREEN, color) if ok else _paint(f"? {top['label']}", BOLD + YELLOW, color)
    alts = ", ".join(f"{a['label']} {_pct(a['p'])}" for a in d.get("alternatives", []))
    line = f"[{_clock(d['frame_timestamp'], tz)}] {head} {_pct(top['p'])}"
    if alts:
        line += _paint(f"   ({'candidats : ' if not ok else ''}{alts})", DIM, color)
    if now is not None:
        delay = (now - _parse(d["frame_timestamp"])).total_seconds()
        line += _paint(f"   latence {max(delay, 0):.1f} s", DIM, color)
    return line


def format_event(msg: dict, now: datetime | None = None, tz: tzinfo | None = None, color: bool = True) -> str | None:
    """Une ligne par message WebSocket ; None pour un type inconnu (ignoré)."""
    kind, d = msg.get("type"), msg.get("data", {})
    if kind == "translation":
        return _translation(d, now, tz, color)
    if kind == "gesture_state":
        label, code = ("je signe", CYAN) if d["state"] == "signing" else ("j'attends", DIM)
        return _paint(f"[{_clock(d['frame_timestamp'], tz)}] ● {label}", code, color)
    if kind == "correction":
        return _paint(f"[{_clock(d['timestamp'], tz)}] correction : {d['old_label']} → {d['new_label']}"
                      f"  ({d['sentence']})", YELLOW, color)
    if kind == "sentence_final":
        return _paint(f"[{_clock(d['frame_timestamp'], tz)}] phrase : {d['sentence']}", BOLD, color)
    if kind == "status":
        return _paint(format_status(d, color=False), DIM, color)
    return None


def format_status(status: dict, color: bool = True) -> str:
    """Met en forme l'état du système sur une ligne, avec couleurs en option."""
    cam = "caméra connectée" if status["camera_connected"] else "caméra déconnectée"
    eng = "moteur actif" if status["engine_active"] else "moteur inactif"
    src = status["source"]
    text = (f"source : {src['name']} ({src['kind']}) · {cam} · {eng} · latence {status['latency_ms']} ms · "
            f"{status['fps_after_selection']:.1f} i/s après présélection")
    return _paint(text, DIM, color)
