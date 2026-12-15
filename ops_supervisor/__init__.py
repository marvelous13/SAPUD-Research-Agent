"""24/7 process supervision and zero-cost macro/VIX shadow telemetry."""
from .macro_vix_radar import collect_radar, compute_alert_state

__all__ = ["collect_radar", "compute_alert_state"]
