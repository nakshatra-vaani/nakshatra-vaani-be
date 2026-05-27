"""
Optional Redis-backed cache.

This implementation gracefully degrades when Redis is unavailable or
`REDIS_URL` is not set. In that case the decorator becomes a no-op and
the wrapped function executes normally.
"""
import pickle
import hashlib
import logging
from typing import Callable, Any
from functools import wraps

from app.config import Config

logger = logging.getLogger(__name__)

# Try to initialize Redis client if REDIS_URL is provided. Keep client None
# on any failure so the rest of the app continues to work.
_redis_client = None
if Config.REDIS_URL:
    try:
        import redis
        # short timeout so startup doesn't hang if Redis not reachable
        _redis_client = redis.from_url(Config.REDIS_URL, socket_connect_timeout=2)
        _redis_client.ping()
        logger.info("Redis cache initialized")
    except Exception as e:
        logger.warning(f"Redis unavailable, continuing without cache: {e}")
        _redis_client = None
else:
    logger.info("REDIS_URL not configured — Redis cache disabled")


def _make_key(fn_name: str, args, kwargs) -> str:
    payload = (fn_name, args, kwargs)
    h = hashlib.sha256(pickle.dumps(payload)).hexdigest()
    return f"cache:{fn_name}:{h}"


def cache_result(ttl_seconds: int = 3600) -> Callable:
    """Decorator that caches function results in Redis when available.

    If Redis is not available the decorator simply calls the function.
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            if _redis_client is None:
                return func(*args, **kwargs)

            key = _make_key(func.__name__, args, kwargs)

            try:
                raw = _redis_client.get(key)
                if raw is not None:
                    return pickle.loads(raw)
            except Exception as e:
                logger.warning(f"Redis GET failed for {key}: {e}")

            result = func(*args, **kwargs)

            try:
                _redis_client.setex(key, ttl_seconds, pickle.dumps(result))
            except Exception as e:
                logger.warning(f"Redis SET failed for {key}: {e}")

            return result

        return wrapper

    return decorator
