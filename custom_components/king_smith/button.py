"""Platform button integration for saving workouts."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import WalkingPadCoordinator
from .entity import WalkingPadEntity
from .walking_pad_ftms import WalkingPadApi


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up button entities."""
    treadmill_name = config_entry.data.get(CONF_NAME) or DOMAIN
    data = hass.data[DOMAIN][config_entry.entry_id]
    walking_pad_api = data["device"]
    coordinator = data["coordinator"]

    async_add_entities([
        SaveWorkoutButton(treadmill_name, walking_pad_api, coordinator),
    ])


class SaveWorkoutButton(WalkingPadEntity, ButtonEntity):
    """Button to save the last workout to calendar."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:calendar-plus"

    def __init__(
        self,
        treadmill_name: str,
        walking_pad_api: WalkingPadApi,
        coordinator: WalkingPadCoordinator,
    ) -> None:
        """Initialize the button."""
        super().__init__(treadmill_name, self.name, walking_pad_api, coordinator)

    @property
    def name(self) -> str:
        """Return the name of the button."""
        return "Save Workout"

    @property
    def unique_id(self) -> str:
        """Return a unique ID."""
        return f"{self._walking_pad_api.mac}_save_workout"

    @property
    def available(self) -> bool:
        """Button is available when there's a pending workout."""
        return self._coordinator.has_pending_session

    async def async_press(self) -> None:
        """Handle button press - save pending workout to calendar."""
        await self._coordinator.save_pending_session()
