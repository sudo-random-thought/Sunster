"""Async client for the Booyood / Sunster Cloud REST API."""
from __future__ import annotations

import asyncio
import hashlib
import logging
import time
from typing import Any

import aiohttp

from .const import (
    API_BASE_URL,
    API_TIMEOUT_SECONDS,
    APP_NAME,
    APP_VERSION,
    DEFAULT_HEADERS,
)

_LOGGER = logging.getLogger(__name__)

_SUCCESS_CODES = {0, 1, "0", "1"}


class SunsterApiError(Exception):
    """Base error communicating with the Booyood/Sunster cloud API."""


class SunsterAuthError(SunsterApiError):
    """Authentication failed or credentials are invalid."""


class SunsterOfflineError(SunsterApiError):
    """Device is offline or unreachable in the cloud."""


class SunsterBusyError(SunsterApiError):
    """The cloud refuses commands for now (heater still answering, or rate limit)."""


class SunsterCommandFailedError(SunsterApiError):
    """The heater did not confirm the command."""


class SunsterCloudClient:
    """Async REST client for https://www.booyoodapp.com/api."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        account: str | None = None,
        password: str | None = None,
        token: str | None = None,
    ) -> None:
        self._session = session
        self._account = account.strip() if account else None
        self._password = password
        self._token = token
        self._login_lock = asyncio.Lock()

    @property
    def token(self) -> str | None:
        """Return the current bearer token."""
        return self._token

    @staticmethod
    def hash_password(password: str) -> str:
        """Return the lowercase MD5 hex digest expected by /user/login."""
        return hashlib.md5(password.encode("utf-8")).hexdigest()

    async def async_login(
        self, account: str | None = None, password: str | None = None
    ) -> str:
        """Authenticate against /user/login and store the returned token."""
        if account is not None:
            self._account = account.strip()
        if password is not None:
            self._password = password

        if not self._account or not self._password:
            raise SunsterAuthError("Account and password are required")

        async with self._login_lock:
            payload = {
                "account": self._account,
                "password": self.hash_password(self._password),
                "language": "en",
                "appName": APP_NAME,
                "appVersion": APP_VERSION,
            }
            data = await self._request(
                "POST",
                "/user/login",
                json_body=payload,
                authenticated=False,
                retry_on_auth=False,
            )
            token = (data.get("data") or {}).get("token") if isinstance(data.get("data"), dict) else None
            if not token:
                raise SunsterAuthError(
                    data.get("message") or "Login succeeded without returning a token"
                )
            self._token = str(token)
            return self._token

    async def async_get_devices(
        self, page_num: int = 1, page_size: int = 50
    ) -> list[dict[str, Any]]:
        """Fetch all devices bound to the authenticated Sunster account."""
        resp = await self._request(
            "GET",
            "/devices/list",
            params={"pageNum": page_num, "pageSize": page_size},
        )
        data = resp.get("data")
        if isinstance(data, dict) and isinstance(data.get("records"), list):
            return [r for r in data["records"] if isinstance(r, dict)]
        if isinstance(data, list):
            return [r for r in data if isinstance(r, dict)]
        return []

    async def async_get_device_state(self, device_id: str | int) -> dict[str, Any]:
        """Fetch cached device state and metadata via GET /devices/{id}."""
        resp = await self._request("GET", f"/devices/{device_id}")
        data = resp.get("data")
        return data if isinstance(data, dict) else {}

    async def async_refresh_device(self, device_id: str | int) -> dict[str, Any]:
        """Trigger an active cloud refresh via POST /devices/iot/refresh/{id}."""
        resp = await self._request(
            "POST", f"/devices/iot/refresh/{device_id}", json_body={}
        )
        data = resp.get("data")
        return data if isinstance(data, dict) else {}

    async def async_turn_on(self, device_id: str | int) -> dict[str, Any]:
        """Power on the heater."""
        return await self._request(
            "POST", f"/devices/iot/open/{device_id}", json_body={}
        )

    async def async_turn_off(self, device_id: str | int) -> dict[str, Any]:
        """Power off the heater."""
        return await self._request(
            "POST", f"/devices/iot/close/{device_id}", json_body={}
        )

    async def async_set_mode(
        self,
        device_id: str | int,
        run_mode: int,
        target_temp: int,
        temp_unit: int,
        run_gear: int,
    ) -> dict[str, Any]:
        """Switch operating mode."""
        payload = {
            "runM": int(run_mode),
            "RunT": int(target_temp),
            "TUnit": int(temp_unit),
            "RunG": int(run_gear),
        }
        return await self._request(
            "POST", f"/devices/iot/modeSwitch/{device_id}", json_body=payload
        )

    async def async_set_temperature(
        self,
        device_id: str | int,
        target_temp: int,
        temp_unit: int,
        run_mode: int,
    ) -> dict[str, Any]:
        """Set target temperature."""
        payload = {
            "RunT": int(target_temp),
            "TUnit": int(temp_unit),
            "runM": int(run_mode),
        }
        return await self._request(
            "POST", f"/devices/iot/setT/{device_id}", json_body=payload
        )

    async def async_set_level(
        self,
        device_id: str | int,
        run_gear: int,
        run_mode: int,
    ) -> dict[str, Any]:
        """Set heat level / ventilation fan speed."""
        payload = {
            "RunG": int(run_gear),
            "runM": int(run_mode),
        }
        return await self._request(
            "POST", f"/devices/iot/setG/{device_id}", json_body=payload
        )

    async def async_set_auto_start_stop(
        self, device_id: str | int, enabled: bool
    ) -> dict[str, Any]:
        """Enable or disable automatic start/stop."""
        payload = {"Auto": "1" if enabled else "0"}
        return await self._request(
            "POST", f"/devices/iot/autoOnOff/{device_id}", json_body=payload
        )

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        authenticated: bool = True,
        retry_on_auth: bool = True,
    ) -> dict[str, Any]:
        """Execute an HTTP request against the Booyood API."""
        if authenticated and not self._token:
            await self.async_login()

        url = f"{API_BASE_URL}{path}"
        headers = dict(DEFAULT_HEADERS)
        if authenticated and self._token:
            headers["Authorization"] = f"Bearer {self._token}"
            headers["token"] = self._token

        query_params: dict[str, Any] = dict(params or {})
        query_params["_t"] = int(time.time() * 1000)
        if method.upper() == "GET":
            query_params.setdefault("appName", APP_NAME)
            query_params.setdefault("appVersion", APP_VERSION)

        body: dict[str, Any] | None = None
        if method.upper() != "GET":
            body = dict(json_body or {})
            body.setdefault("appName", APP_NAME)
            body.setdefault("appVersion", APP_VERSION)

        timeout = aiohttp.ClientTimeout(total=API_TIMEOUT_SECONDS)

        try:
            async with self._session.request(
                method,
                url,
                params=query_params,
                json=body,
                headers=headers,
                timeout=timeout,
            ) as resp:
                status = resp.status
                try:
                    payload = await resp.json(content_type=None)
                except (ValueError, aiohttp.ContentTypeError) as err:
                    text = await resp.text()
                    if status == 401:
                        payload = {"code": 401, "message": "Unauthorized"}
                    else:
                        raise SunsterApiError(
                            f"Invalid JSON from {path} (HTTP {status}): {text[:200]}"
                        ) from err
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise SunsterApiError(f"Request to {path} failed: {err}") from err

        if not isinstance(payload, dict):
            raise SunsterApiError(f"Unexpected response format from {path}")

        code = payload.get("code")
        message = str(payload.get("message") or payload.get("msg") or "")

        if status == 401 or code in (401, "401"):
            if authenticated and retry_on_auth and self._account and self._password:
                _LOGGER.debug("Token expired on %s; re-authenticating", path)
                self._token = None
                await self.async_login()
                return await self._request(
                    method,
                    path,
                    params=params,
                    json_body=json_body,
                    authenticated=True,
                    retry_on_auth=False,
                )
            raise SunsterAuthError(message or "Authentication failed (401)")

        if status == 429:
            raise SunsterBusyError(message or "Too many requests")

        if status >= 400:
            raise SunsterApiError(f"HTTP {status} from {path}: {message}")

        if code not in _SUCCESS_CODES:
            if not authenticated and code in (400, 403, 500, 1001, 1002):
                # Login rejections often return non-zero code with a descriptive message.
                raise SunsterAuthError(message or f"Login rejected (code {code})")
            lowered = message.lower()
            if "offline" in lowered or "not online" in lowered:
                raise SunsterOfflineError(message or "Device is offline")
            if "busy" in lowered or "too many requests" in lowered:
                raise SunsterBusyError(message)
            if "operation failed" in lowered:
                raise SunsterCommandFailedError(message)
            if "token" in lowered or "auth" in lowered or "password" in lowered:
                raise SunsterAuthError(message or f"Auth error (code {code})")
            raise SunsterApiError(message or f"API error (code {code}) on {path}")

        return payload
