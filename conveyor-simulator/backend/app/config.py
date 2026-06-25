import os

OPENWM_URL: str = os.getenv("OPENWM_URL", "http://openwm-api:8000")
BELT_SPEED: float = float(os.getenv("BELT_SPEED", "60.0"))
TICK_INTERVAL: float = float(os.getenv("TICK_INTERVAL", "0.1"))
CLOSER_DWELL: float = float(os.getenv("CLOSER_DWELL", "3.0"))
CORS_ORIGINS: str = os.getenv("CORS_ORIGINS", "*")
