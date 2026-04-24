from __future__ import annotations

import json
import os
from pathlib import Path
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

VALID_PARK_IDS = {3, 6, 8, 9, 12}


class PollingConfig(BaseModel):
    interval_minutes: int = Field(gt=0)
    booking_horizon_weeks: int = Field(gt=0)
    request_timeout_seconds: int = Field(gt=0)
    max_retries: int = Field(ge=0)


class VPNConfig(BaseModel):
    enabled: bool
    proxy_url: str | None = None


class NotificationsConfig(BaseModel):
    provider: Literal["ntfy"]
    topic: str
    server: str = "https://ntfy.sh"

    @field_validator("topic")
    @classmethod
    def validate_topic(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("notifications.topic must not be empty")
        return stripped

    @field_validator("server")
    @classmethod
    def validate_server(cls, value: str) -> str:
        if not value.startswith(("http://", "https://")):
            raise ValueError("notifications.server must start with http:// or https://")
        return value.rstrip("/")


VALID_WEEKDAYS = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}


class SearchConfig(BaseModel):
    parks: list[int]
    exclude_ada: bool = True
    overnight_only: bool = True
    check_in_weekdays: list[str]
    nights: int = Field(gt=0)
    include_horse: bool = False
    exclude_rv: bool = False

    @field_validator("check_in_weekdays")
    @classmethod
    def validate_weekdays(cls, values: list[str]) -> list[str]:
        if not values:
            raise ValueError("search.check_in_weekdays must not be empty")
        normalized = [v.lower() for v in values]
        invalid = sorted(set(normalized) - VALID_WEEKDAYS)
        if invalid:
            raise ValueError(f"search.check_in_weekdays has invalid days: {invalid}")
        return normalized

    @field_validator("parks")
    @classmethod
    def validate_parks(cls, values: list[int]) -> list[int]:
        if not values:
            raise ValueError("search.parks must not be empty")
        unsupported = sorted(set(values) - VALID_PARK_IDS)
        if unsupported:
            raise ValueError(
                f"search.parks has unsupported park IDs: {unsupported}; expected subset of {sorted(VALID_PARK_IDS)}"
            )
        return values


class BlackoutWeekend(BaseModel):
    start: date
    end: date | None = None
    reason: str | None = None

    @field_validator("end")
    @classmethod
    def validate_end(cls, value: date | None, info):
        if value is None:
            return value
        start = info.data.get("start")
        if start is not None and value < start:
            raise ValueError("blackout_weekends.end must be on or after start")
        return value


class AppConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    polling: PollingConfig
    vpn: VPNConfig
    notifications: NotificationsConfig
    search: SearchConfig
    blackout_weekends: list[BlackoutWeekend] = Field(default_factory=list)

    def resolved_proxy_url(self) -> str | None:
        return os.getenv("NORDVPN_PROXY_URL") or self.vpn.proxy_url


class ConfigLoadError(RuntimeError):
    pass


def load_config(path: str | Path) -> AppConfig:
    config_path = Path(path)
    try:
        raw_data = json.loads(config_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigLoadError(f"Config file not found: {config_path}") from exc
    except json.JSONDecodeError as exc:
        raise ConfigLoadError(f"Invalid JSON in config file {config_path}: {exc}") from exc

    try:
        return AppConfig.model_validate(raw_data)
    except ValidationError as exc:
        raise ConfigLoadError(f"Config validation failed for {config_path}: {exc}") from exc
