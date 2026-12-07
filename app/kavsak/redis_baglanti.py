"""Redis bağlantısı. Redis kapalıyken uygulama çökmez (D01): çağıranlar
RedisError'u yakalayıp önbelleksiz / yedek yoldan devam eder."""
import redis

from .config import ayarlar

_istemci = None


def redis_istemci() -> redis.Redis:
    global _istemci
    if _istemci is None:
        _istemci = redis.Redis.from_url(
            ayarlar().REDIS_URL,
            socket_connect_timeout=1,
            socket_timeout=2,
            health_check_interval=10,
        )
    return _istemci


def redis_ayarla(istemci) -> None:
    """Testler için (fakeredis vb.)."""
    global _istemci
    _istemci = istemci
