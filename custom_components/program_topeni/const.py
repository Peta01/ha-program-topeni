"""Konstanty integrace Program topení."""

DOMAIN = "program_topeni"
NAME = "Program topení"

CONF_CLIMATE = "climate_entity"

STORAGE_KEY = DOMAIN
STORAGE_VERSION = 1

# Když termostat nehlásí min_temp / max_temp.
FALLBACK_MIN_TEMP = 5.0
FALLBACK_MAX_TEMP = 30.0

SERVICE_SET_SCHEDULE = "set_schedule"
SERVICE_SET_VACATION = "set_vacation"
SERVICE_CANCEL_VACATION = "cancel_vacation"
SERVICE_APPLY_NOW = "apply_now"

FRONTEND_URL = f"/{DOMAIN}/program-topeni-card.js"
