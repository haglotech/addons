"""Konstanten für HAGLO Stimme."""

DOMAIN = "haglo_stimme"

CONF_URL = "url"
CONF_MODEL = "model"
CONF_WARM = "warm_cache"
CONF_TIMEOUT = "timeout"

DEFAULT_URL = "http://local-haglo-frija:8099/v1"
DEFAULT_MODEL = "haglo-frija-1-0.6b"
DEFAULT_TIMEOUT = 60

# Wie lange ein Gespräch (für Rückfragen) offen bleibt, in Sekunden
HISTORY_TTL = 300
HISTORY_TURNS = 6
