"""Bound and normalize untrusted profile fields before storing or scoring them."""


def object_body(value):
    if not isinstance(value, dict):
        raise ValueError("A JSON object is required")
    return value


def text_value(value, field, limit=100):
    if not isinstance(value, str):
        raise ValueError(f"{field} must be a string")
    result = value.strip()
    if not result or len(result) > limit:
        raise ValueError(f"{field} must contain 1 to {limit} characters")
    return result


def string_list(value, field, limit=50, item_limit=50):
    if not isinstance(value, list) or len(value) > limit:
        raise ValueError(f"{field} must be a list of at most {limit} values")
    result = []
    for item in value:
        if not isinstance(item, str) or len(item) > item_limit:
            raise ValueError(f"{field} contains an invalid value")
        item = item.strip()
        if item and item not in result:
            result.append(item)
    return result


MAX_MOVIE_ID = 2**31 - 1  # what an integer column holds


def movie_ids(value, field, limit=500):
    if not isinstance(value, list) or len(value) > limit:
        raise ValueError(f"{field} must be a list of at most {limit} movie IDs")
    result = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, int) or not 0 < item <= MAX_MOVIE_ID:
            raise ValueError(f"{field} must contain positive integer movie IDs")
        if item not in result:
            result.append(item)
    return result


def movie_id(value):
    if isinstance(value, bool) or not isinstance(value, int) or not 0 < value <= MAX_MOVIE_ID:
        raise ValueError("movieId must be a positive integer")
    return value


def flag(value, field):
    if not isinstance(value, bool):
        raise ValueError(f"{field} must be true or false")
    return value


def stars(value):
    """A rating of 1 to 5 stars, or None for no rating."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 5:
        raise ValueError("rating must be a whole number from 1 to 5")
    return value


def bounded_int(value, default, minimum, maximum):
    """Parse a query or body number and keep it inside [minimum, maximum]."""
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return min(max(number, minimum), maximum)
