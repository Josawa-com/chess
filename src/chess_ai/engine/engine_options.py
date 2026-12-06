"""Read and validate actual UCI options advertised by the engine."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from chess_ai.core.config import EngineSettings
from chess_ai.engine.engine_models import EngineOptionSpec, OptionApplication
from chess_ai.errors import EngineConfigurationError


def read_option_specs(options: Mapping[str, Any]) -> tuple[EngineOptionSpec, ...]:
    specs: list[EngineOptionSpec] = []
    for name, option in options.items():
        specs.append(
            EngineOptionSpec(
                name=str(name),
                type=str(getattr(option, "type", "unknown")),
                default=getattr(option, "default", None),
                min=_optional_int(getattr(option, "min", None)),
                max=_optional_int(getattr(option, "max", None)),
                var=tuple(getattr(option, "var", ()) or ()),
            )
        )
    return tuple(sorted(specs, key=lambda item: item.name.lower()))


async def apply_engine_options(
    engine: Any,
    settings: EngineSettings,
    specs: tuple[EngineOptionSpec, ...],
) -> OptionApplication:
    by_name = {spec.name: spec for spec in specs}
    warnings: list[str] = []
    payload: dict[str, Any] = {}

    threads = by_name.get("Threads")
    if threads is None:
        warnings.append("engine does not advertise Threads; configured value was not applied")
    else:
        payload["Threads"] = _validate_spin("Threads", settings.threads, threads)

    hash_option = by_name.get("Hash")
    if hash_option is None:
        warnings.append("engine does not advertise Hash; configured value was not applied")
    else:
        payload["Hash"] = _validate_spin("Hash", settings.hash_mb, hash_option)

    multipv_option = by_name.get("MultiPV")
    if multipv_option is None:
        if settings.multipv != 1:
            warnings.append("engine does not advertise MultiPV; only one line is available")
    elif settings.multipv > (multipv_option.max or settings.multipv):
        raise EngineConfigurationError(
            "configured MultiPV exceeds the engine limit",
            details={
                "multipv": settings.multipv,
                "engine_max": multipv_option.max,
            },
        )

    show_wdl = by_name.get("UCI_ShowWDL")
    if show_wdl is None:
        warnings.append("engine does not advertise UCI_ShowWDL")
    elif show_wdl.type == "check":
        payload["UCI_ShowWDL"] = settings.show_wdl

    if settings.skill_level is not None:
        skill = by_name.get("Skill Level")
        if skill is None:
            warnings.append("engine does not advertise Skill Level; value was not applied")
        else:
            payload["Skill Level"] = _validate_spin("Skill Level", settings.skill_level, skill)

    if payload:
        try:
            await engine.configure(payload)
        except Exception as exc:
            raise EngineConfigurationError(
                "engine rejected the requested UCI options",
                details={"options": sorted(payload), "error": str(exc)},
            ) from exc

    return OptionApplication(applied=payload, warnings=tuple(warnings))


def _validate_spin(name: str, value: int, spec: EngineOptionSpec) -> int:
    if spec.type != "spin":
        raise EngineConfigurationError(
            f"{name} is not a spin option",
            details={"type": spec.type},
        )
    if spec.min is not None and value < spec.min:
        raise EngineConfigurationError(
            f"{name} is below the engine minimum",
            details={"value": value, "min": spec.min},
        )
    if spec.max is not None and value > spec.max:
        raise EngineConfigurationError(
            f"{name} is above the engine maximum",
            details={"value": value, "max": spec.max},
        )
    return value


def _optional_int(value: object) -> int | None:
    if value is None:
        return None
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None
