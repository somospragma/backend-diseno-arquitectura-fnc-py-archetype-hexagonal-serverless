"""Configuracion de pytest: perfiles de hypothesis (PBT-08: shrinking y reproducibilidad)."""

from __future__ import annotations

import os

from hypothesis import HealthCheck, settings

# Shrinking activo (por defecto). En fallo, hypothesis imprime el blob `@reproduce_failure`
# (equivalente al seed). En CI usar HYPOTHESIS_PROFILE=ci para derandomizar y loguear.
settings.register_profile(
    "dev",
    max_examples=100,
    deadline=None,
    print_blob=True,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.register_profile(
    "ci",
    max_examples=200,
    deadline=None,
    print_blob=True,
    derandomize=True,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "dev"))
