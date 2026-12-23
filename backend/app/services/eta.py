import math
from typing import Optional, Tuple

from app.core.config import get_settings
from app.core.constants import get_demo_coordinates
from app.models import UserProfile


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in kilometers between two WGS-84 coordinates."""
    r = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def resolve_user_coordinates(profile: Optional[UserProfile]) -> Tuple[Optional[float], Optional[float], bool, str]:
    """Return (lat, lng, is_verified_user_address, source_label)."""
    if profile and profile.lat is not None and profile.lng is not None:
        if profile.is_demo_address:
            return profile.lat, profile.lng, False, "demo_address"
        return profile.lat, profile.lng, True, "user_address"
    if profile and profile.city:
        lat, lng, _label = get_demo_coordinates(profile.city)
        return lat, lng, False, "demo_city_center"
    return None, None, False, "missing_coordinates"


def calculate_travel_minutes(
    rest_lat: float,
    rest_lng: float,
    user_lat: Optional[float],
    user_lng: Optional[float],
) -> Tuple[Optional[float], Optional[int]]:
    """
    Deterministic road-distance travel time model:
      road_km = haversine_km(rest, user) * road_winding_factor (1.25)
      travel_minutes = ceil((road_km / avg_delivery_speed_kmph) * 60) + 3 min pickup buffer
    """
    if user_lat is None or user_lng is None:
        return None, None
    settings = get_settings()
    straight_km = haversine_km(rest_lat, rest_lng, user_lat, user_lng)
    road_km = straight_km * settings.road_winding_factor
    travel_min = math.ceil((road_km / max(settings.avg_delivery_speed_kmph, 1.0)) * 60.0) + 3
    return round(road_km, 2), max(5, travel_min)


def calculate_eta(
    prep_minutes: int,
    rest_lat: float,
    rest_lng: float,
    profile: Optional[UserProfile],
) -> Tuple[Optional[float], Optional[int], Optional[int], bool, str]:
    """
    ETA = prep_minutes + distance-based travel_minutes.
    Returns (distance_km, travel_minutes, total_eta_minutes, eta_verified, eta_source).
    """
    user_lat, user_lng, verified, source = resolve_user_coordinates(profile)
    distance_km, travel_min = calculate_travel_minutes(rest_lat, rest_lng, user_lat, user_lng)
    if travel_min is None:
        return None, None, None, False, source
    return distance_km, travel_min, int(prep_minutes) + int(travel_min), verified, source
