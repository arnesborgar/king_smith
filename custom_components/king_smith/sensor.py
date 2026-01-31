"""Platform sensor integration."""
from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
    RestoreSensor,
)
from homeassistant.components.sensor.const import UnitOfTime
from homeassistant.config_entries import ConfigEntry

from homeassistant.const import CONF_NAME, UnitOfLength, UnitOfSpeed
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from .const import DOMAIN, CONF_REALTIME_SENSORS, DEFAULT_REALTIME_SENSORS
from .coordinator import WalkingPadCoordinator
from .entity import WalkingPadEntity
from .walking_pad_ftms import WalkingPadApi


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up entity."""
    treadmillName = config_entry.data.get(CONF_NAME) or DOMAIN
    data = hass.data[DOMAIN][config_entry.entry_id]
    walking_pad_api = data["device"]
    coordinator = data["coordinator"]

    # Check if real-time sensors are enabled (default: disabled)
    realtime_enabled = config_entry.options.get(CONF_REALTIME_SENSORS, DEFAULT_REALTIME_SENSORS)

    entities = []

    # Real-time sensors (only if enabled) - show current session data
    if realtime_enabled:
        entities.extend([
            DistanceSensor(treadmillName, walking_pad_api, coordinator),
            TimeSensor(treadmillName, walking_pad_api, coordinator),
            SpeedSensor(treadmillName, walking_pad_api, coordinator),
            StepsSensor(treadmillName, walking_pad_api, coordinator),
            StepCadenceSensor(treadmillName, walking_pad_api, coordinator),
            CaloriesSensor(treadmillName, walking_pad_api, coordinator),
        ])

    # Last Session sensors - update once when workout completes
    entities.extend([
        LastSessionDistanceSensor(treadmillName, walking_pad_api, coordinator),
        LastSessionTimeSensor(treadmillName, walking_pad_api, coordinator),
        LastSessionStepsSensor(treadmillName, walking_pad_api, coordinator),
        LastSessionCaloriesSensor(treadmillName, walking_pad_api, coordinator),
        LastSessionAvgSpeedSensor(treadmillName, walking_pad_api, coordinator),
    ])

    async_add_entities(entities)


class DistanceSensor(WalkingPadEntity, SensorEntity):
    """Session Distance walked in the current session."""

    _attr_native_unit_of_measurement = UnitOfLength.KILOMETERS
    _attr_device_class = SensorDeviceClass.DISTANCE
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_has_entity_name = True

    def __init__(
        self,
        treadmillName: str,
        walking_pad_api: WalkingPadApi,
        coordinator: WalkingPadCoordinator,
    ) -> None:
        self._state = 0.0
        super().__init__(treadmillName, self.name, walking_pad_api, coordinator)

    @callback
    def _handle_coordinator_update(self) -> None:
        self._state = self._walking_pad_api.distance / 100
        self.async_write_ha_state()

    @property
    def native_value(self):
        """Return the state of the sensor."""
        return self._state

    @property
    def unique_id(self) -> str:
        """Return a unique ID."""
        return f"{self._walking_pad_api.mac}_distance"

    @property
    def name(self) -> str:
        """Return the name of the sensor."""
        return "Distance"


class TimeSensor(WalkingPadEntity, SensorEntity):
    """Session Time walked in the current session."""

    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_has_entity_name = True

    def __init__(
        self,
        treadmillName: str,
        walking_pad_api: WalkingPadApi,
        coordinator: WalkingPadCoordinator,
    ) -> None:
        self._state = 0
        super().__init__(treadmillName, self.name, walking_pad_api, coordinator)

    @callback
    def _handle_coordinator_update(self) -> None:
        self._state = self._walking_pad_api.time
        self.async_write_ha_state()

    @property
    def native_value(self):
        """Return the state of the sensor."""
        return self._state

    @property
    def unique_id(self) -> str:
        """Return a unique ID."""
        return f"{self._walking_pad_api.mac}_time"

    @property
    def name(self) -> str:
        """Return the name of the sensor."""
        return "Duration"


class SpeedSensor(WalkingPadEntity, SensorEntity):
    """Speed walked in the current session."""

    _attr_native_unit_of_measurement = UnitOfSpeed.KILOMETERS_PER_HOUR
    _attr_device_class = SensorDeviceClass.SPEED
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_has_entity_name = True

    def __init__(
        self,
        treadmillName: str,
        walking_pad_api: WalkingPadApi,
        coordinator: WalkingPadCoordinator,
    ) -> None:
        self._state = 0.0
        super().__init__(treadmillName, self.name, walking_pad_api, coordinator)

    @callback
    def _handle_coordinator_update(self) -> None:
        self._state = self._walking_pad_api.speed / 10
        self.async_write_ha_state()

    @property
    def native_value(self):
        """Return the state of the sensor."""
        return self._state

    @property
    def unique_id(self) -> str:
        """Return a unique ID."""
        return f"{self._walking_pad_api.mac}_speed"

    @property
    def name(self) -> str:
        """Return the name of the sensor."""
        return "Speed"


class StepsSensor(WalkingPadEntity, SensorEntity):
    """Steps walked in the current session."""

    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_has_entity_name = True
    _attr_icon = "mdi:walk"

    def __init__(
        self,
        treadmillName: str,
        walking_pad_api: WalkingPadApi,
        coordinator: WalkingPadCoordinator,
    ) -> None:
        self._state = 0
        super().__init__(treadmillName, self.name, walking_pad_api, coordinator)

    @callback
    def _handle_coordinator_update(self) -> None:
        self._state = self._walking_pad_api.steps
        self.async_write_ha_state()

    @property
    def native_value(self):
        """Return the state of the sensor."""
        return self._state

    @property
    def unique_id(self) -> str:
        """Return a unique ID."""
        return f"{self._walking_pad_api.mac}_steps"

    @property
    def name(self) -> str:
        """Return the name of the sensor."""
        return "Steps"


class StepCadenceSensor(WalkingPadEntity, SensorEntity):
    """Steps cadence in steps per minute."""

    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_has_entity_name = True
    _attr_suggested_display_precision = 1
    _attr_icon = "mdi:walk"
    def __init__(
        self,
        treadmillName: str,
        walking_pad_api: WalkingPadApi,
        coordinator: WalkingPadCoordinator,
    ) -> None:
        self._state = 0.0
        super().__init__(treadmillName, self.name, walking_pad_api, coordinator)

    @callback
    def _handle_coordinator_update(self) -> None:
        self._state = self._walking_pad_api.step_cadence
        self.async_write_ha_state()

    @property
    def native_value(self):
        """Return the state of the sensor."""
        return self._state

    @property
    def unique_id(self) -> str:
        """Return a unique ID."""
        return f"{self._walking_pad_api.mac}_step_cadence"

    @property
    def name(self) -> str:
        """Return the name of the sensor."""
        return "Step Cadence"


class CaloriesSensor(WalkingPadEntity, SensorEntity):
    """Calories burned in the current session."""

    _attr_native_unit_of_measurement = "kcal"
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_has_entity_name = True
    _attr_icon = "mdi:fire"

    def __init__(
        self,
        treadmillName: str,
        walking_pad_api: WalkingPadApi,
        coordinator: WalkingPadCoordinator,
    ) -> None:
        self._state = 0
        super().__init__(treadmillName, self.name, walking_pad_api, coordinator)

    @callback
    def _handle_coordinator_update(self) -> None:
        self._state = self._walking_pad_api.calories
        self.async_write_ha_state()

    @property
    def native_value(self):
        """Return the state of the sensor."""
        return self._state

    @property
    def unique_id(self) -> str:
        """Return a unique ID."""
        return f"{self._walking_pad_api.mac}_calories"

    @property
    def name(self) -> str:
        """Return the name of the sensor."""
        return "Calories"


class TotalDistanceSensor(WalkingPadEntity, RestoreSensor):
    """Last Session Distance - updates only when workout completes."""

    _attr_native_unit_of_measurement = UnitOfLength.KILOMETERS
    _attr_device_class = SensorDeviceClass.DISTANCE
    _attr_has_entity_name = True

    def __init__(
        self,
        treadmillName: str,
        walking_pad_api: WalkingPadApi,
        coordinator: WalkingPadCoordinator,
    ) -> None:
        self._state = 0.0
        self._last_time = 0
        self._peak_distance = 0
        super().__init__(treadmillName, self.name, walking_pad_api, coordinator)

    @property
    def available(self) -> bool:
        """Always available - stores historical data."""
        return True

    async def async_added_to_hass(self) -> None:
        """Restore native_value."""
        await super().async_added_to_hass()
        if (last_sensor_data := await self.async_get_last_sensor_data()) is not None:
            if last_sensor_data.native_value is not None:
                self._state = last_sensor_data.native_value
        self.async_write_ha_state()

    @callback
    def _handle_coordinator_update(self) -> None:
        current_time = self._walking_pad_api.time
        current_distance = self._walking_pad_api.distance
        # Track peak distance during session
        if current_distance > self._peak_distance:
            self._peak_distance = current_distance
        # Session ended when time resets to lower value
        if self._last_time > 0 and current_time < self._last_time:
            # Capture the peak distance from the session
            self._state = self._peak_distance / 100
            self._peak_distance = 0
            self.async_write_ha_state()
        self._last_time = current_time

    @property
    def native_value(self):
        """Return the state of the sensor."""
        return self._state

    @property
    def unique_id(self) -> str:
        """Return a unique ID."""
        return f"{self._walking_pad_api.mac}_last_session_distance"

    @property
    def name(self) -> str:
        """Return the name of the sensor."""
        return "Last Session Distance"


# Alias for backward compatibility
LastSessionDistanceSensor = TotalDistanceSensor


class TotalTimeSensor(WalkingPadEntity, RestoreSensor):
    """Last Session Duration - updates only when workout completes."""

    _attr_native_unit_of_measurement = "min"
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_has_entity_name = True
    _attr_suggested_display_precision = 1

    def __init__(
        self,
        treadmillName: str,
        walking_pad_api: WalkingPadApi,
        coordinator: WalkingPadCoordinator,
    ) -> None:
        self._state = 0.0
        self._last_time = 0
        self._peak_time = 0
        super().__init__(treadmillName, self.name, walking_pad_api, coordinator)

    @property
    def available(self) -> bool:
        """Always available - stores historical data."""
        return True

    async def async_added_to_hass(self) -> None:
        """Restore native_value."""
        await super().async_added_to_hass()
        if (last_sensor_data := await self.async_get_last_sensor_data()) is not None:
            if last_sensor_data.native_value is not None:
                self._state = last_sensor_data.native_value
        self.async_write_ha_state()

    @callback
    def _handle_coordinator_update(self) -> None:
        current_time = self._walking_pad_api.time
        # Track peak time during session
        if current_time > self._peak_time:
            self._peak_time = current_time
        # Session ended when time resets to lower value
        if self._last_time > 0 and current_time < self._last_time:
            # Convert seconds to minutes
            self._state = round(self._peak_time / 60, 1)
            self._peak_time = 0
            self.async_write_ha_state()
        self._last_time = current_time

    @property
    def native_value(self):
        """Return the state of the sensor."""
        return self._state

    @property
    def unique_id(self) -> str:
        """Return a unique ID."""
        return f"{self._walking_pad_api.mac}_last_session_time"

    @property
    def name(self) -> str:
        """Return the name of the sensor."""
        return "Last Session Duration"


# Alias for backward compatibility
LastSessionTimeSensor = TotalTimeSensor


class TotalStepsSensor(WalkingPadEntity, RestoreSensor):
    """Last Session Steps - updates only when workout completes."""

    _attr_has_entity_name = True
    _attr_icon = "mdi:walk"

    def __init__(
        self,
        treadmillName: str,
        walking_pad_api: WalkingPadApi,
        coordinator: WalkingPadCoordinator,
    ) -> None:
        self._state = 0
        self._last_time = 0
        self._peak_steps = 0
        super().__init__(treadmillName, self.name, walking_pad_api, coordinator)

    @property
    def available(self) -> bool:
        """Always available - stores historical data."""
        return True

    async def async_added_to_hass(self) -> None:
        """Restore native_value."""
        await super().async_added_to_hass()
        if (last_sensor_data := await self.async_get_last_sensor_data()) is not None:
            if last_sensor_data.native_value is not None:
                self._state = last_sensor_data.native_value
        self.async_write_ha_state()

    @callback
    def _handle_coordinator_update(self) -> None:
        current_time = self._walking_pad_api.time
        current_steps = self._walking_pad_api.steps
        # Track peak steps during session
        if current_steps > self._peak_steps:
            self._peak_steps = current_steps
        # Session ended when time resets to lower value
        if self._last_time > 0 and current_time < self._last_time:
            self._state = self._peak_steps
            self._peak_steps = 0
            self.async_write_ha_state()
        self._last_time = current_time

    @property
    def native_value(self):
        """Return the state of the sensor."""
        return self._state

    @property
    def unique_id(self) -> str:
        """Return a unique ID."""
        return f"{self._walking_pad_api.mac}_last_session_steps"

    @property
    def name(self) -> str:
        """Return the name of the sensor."""
        return "Last Session Steps"


# Alias for backward compatibility
LastSessionStepsSensor = TotalStepsSensor


class TotalCaloriesSensor(WalkingPadEntity, RestoreSensor):
    """Last Session Calories - updates only when workout completes."""

    _attr_native_unit_of_measurement = "kcal"
    _attr_has_entity_name = True
    _attr_icon = "mdi:fire"

    def __init__(
        self,
        treadmillName: str,
        walking_pad_api: WalkingPadApi,
        coordinator: WalkingPadCoordinator,
    ) -> None:
        self._state = 0
        self._last_time = 0
        self._peak_calories = 0
        super().__init__(treadmillName, self.name, walking_pad_api, coordinator)

    @property
    def available(self) -> bool:
        """Always available - stores historical data."""
        return True

    async def async_added_to_hass(self) -> None:
        """Restore native_value."""
        await super().async_added_to_hass()
        if (last_sensor_data := await self.async_get_last_sensor_data()) is not None:
            if last_sensor_data.native_value is not None:
                self._state = last_sensor_data.native_value
        self.async_write_ha_state()

    @callback
    def _handle_coordinator_update(self) -> None:
        current_time = self._walking_pad_api.time
        current_calories = self._walking_pad_api.calories
        # Track peak calories during session
        if current_calories > self._peak_calories:
            self._peak_calories = current_calories
        # Session ended when time resets to lower value
        if self._last_time > 0 and current_time < self._last_time:
            self._state = self._peak_calories
            self._peak_calories = 0
            self.async_write_ha_state()
        self._last_time = current_time

    @property
    def native_value(self):
        """Return the state of the sensor."""
        return self._state

    @property
    def unique_id(self) -> str:
        """Return a unique ID."""
        return f"{self._walking_pad_api.mac}_last_session_calories"

    @property
    def name(self) -> str:
        """Return the name of the sensor."""
        return "Last Session Calories"


# Alias for backward compatibility
LastSessionCaloriesSensor = TotalCaloriesSensor


class LastSessionAvgSpeedSensor(WalkingPadEntity, RestoreSensor):
    """Last Session Average Speed - updates only when workout completes."""

    _attr_native_unit_of_measurement = UnitOfSpeed.KILOMETERS_PER_HOUR
    _attr_device_class = SensorDeviceClass.SPEED
    _attr_has_entity_name = True
    _attr_suggested_display_precision = 2

    def __init__(
        self,
        treadmillName: str,
        walking_pad_api: WalkingPadApi,
        coordinator: WalkingPadCoordinator,
    ) -> None:
        self._state = 0.0
        self._last_time = 0
        self._peak_distance = 0
        self._peak_time = 0
        super().__init__(treadmillName, self.name, walking_pad_api, coordinator)

    @property
    def available(self) -> bool:
        """Always available - stores historical data."""
        return True

    async def async_added_to_hass(self) -> None:
        """Restore native_value."""
        await super().async_added_to_hass()
        if (last_sensor_data := await self.async_get_last_sensor_data()) is not None:
            if last_sensor_data.native_value is not None:
                self._state = last_sensor_data.native_value
        self.async_write_ha_state()

    @callback
    def _handle_coordinator_update(self) -> None:
        current_time = self._walking_pad_api.time
        current_distance = self._walking_pad_api.distance
        # Track peak values during session
        if current_distance > self._peak_distance:
            self._peak_distance = current_distance
        if current_time > self._peak_time:
            self._peak_time = current_time
        # Session ended when time resets to lower value
        if self._last_time > 0 and current_time < self._last_time:
            if self._peak_time > 0:
                # Calculate avg speed: distance (km) / time (hours)
                dist_km = self._peak_distance / 100
                time_hours = self._peak_time / 3600
                self._state = round(dist_km / time_hours, 2) if time_hours > 0 else 0
            self._peak_distance = 0
            self._peak_time = 0
            self.async_write_ha_state()
        self._last_time = current_time

    @property
    def native_value(self):
        """Return the state of the sensor."""
        return self._state

    @property
    def unique_id(self) -> str:
        """Return a unique ID."""
        return f"{self._walking_pad_api.mac}_last_session_avg_speed"

    @property
    def name(self) -> str:
        """Return the name of the sensor."""
        return "Last Session Avg Speed"
