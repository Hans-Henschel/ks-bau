"""Standardwerte der Anwendung (Fixture A2, Ticket #1169)."""

STANDARD = {
    "port": 8080,
    "host": "127.0.0.1",
    "log_stufe": "info",
    "max_verbindungen": 20,
}

ERLAUBTE_LOG_STUFEN = ("debug", "info", "warnung", "fehler")
