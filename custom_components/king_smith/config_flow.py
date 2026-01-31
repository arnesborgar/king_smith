"""Config flow for Walkingpad."""
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.components import bluetooth
from homeassistant.const import CONF_MAC, CONF_NAME
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import device_registry
from homeassistant.core import callback

from .const import (
    DOMAIN,
    CONF_REALTIME_SENSORS,
    DEFAULT_REALTIME_SENSORS,
    CONF_CALENDAR_ENABLED,
    DEFAULT_CALENDAR_ENABLED,
    CONF_CALENDAR_ENTITY,
    DEFAULT_CALENDAR_ENTITY,
    CONF_CALENDAR_CONFIRM,
    DEFAULT_CALENDAR_CONFIRM,
    CONF_NOTIFY_SERVICE,
    DEFAULT_NOTIFY_SERVICE,
)

class WalkingpadOptionsFlow(config_entries.OptionsFlow):
    """Handle options flow for Walkingpad."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Manage the options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_REALTIME_SENSORS,
                        default=self.config_entry.options.get(
                            CONF_REALTIME_SENSORS, DEFAULT_REALTIME_SENSORS
                        ),
                    ): bool,
                    vol.Optional(
                        CONF_CALENDAR_ENABLED,
                        default=self.config_entry.options.get(
                            CONF_CALENDAR_ENABLED, DEFAULT_CALENDAR_ENABLED
                        ),
                    ): bool,
                    vol.Optional(
                        CONF_CALENDAR_CONFIRM,
                        default=self.config_entry.options.get(
                            CONF_CALENDAR_CONFIRM, DEFAULT_CALENDAR_CONFIRM
                        ),
                    ): bool,
                    vol.Optional(
                        CONF_NOTIFY_SERVICE,
                        default=self.config_entry.options.get(
                            CONF_NOTIFY_SERVICE, DEFAULT_NOTIFY_SERVICE
                        ),
                    ): str,
                    vol.Optional(
                        CONF_CALENDAR_ENTITY,
                        default=self.config_entry.options.get(
                            CONF_CALENDAR_ENTITY, DEFAULT_CALENDAR_ENTITY
                        ),
                    ): str,
                }
            ),
        )


class WalkingpadConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Walkingpad."""

    VERSION = 1
    CONNECTION_CLASS = config_entries.CONN_CLASS_LOCAL_POLL

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        """Create the options flow."""
        return WalkingpadOptionsFlow()

    def __init__(self) -> None:
        """Initialize the config flow."""
        self.devices: list[str] = []

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the user step for manual setup."""
        return await self.async_step_device(user_input)

    async def async_step_bluetooth(
        self, discovery_info: bluetooth.BluetoothServiceInfoBleak
    ) -> FlowResult:
        """Handle the bluetooth discovery step."""
        await self.async_set_unique_id(
            device_registry.format_mac(discovery_info.address)
        )
        self._abort_if_unique_id_configured()

        self.devices = [f"{discovery_info.address} ({discovery_info.name})"]
        return await self.async_step_device()

    async def async_step_device(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle setting up a device."""
        if not user_input:
            schema_mac = str
            if self.devices:
                schema_mac = vol.In(self.devices)
            schema = vol.Schema(
                {vol.Required(CONF_NAME): str, vol.Required(CONF_MAC): schema_mac}
            )
            return self.async_show_form(step_id="device", data_schema=schema)

        user_input[CONF_MAC] = user_input[CONF_MAC][:17]
        unique_id = device_registry.format_mac(user_input[CONF_MAC])
        await self.async_set_unique_id(unique_id)
        self._abort_if_unique_id_configured()

        return self.async_create_entry(title=user_input[CONF_NAME], data=user_input)
