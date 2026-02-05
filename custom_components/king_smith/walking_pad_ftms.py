"""Walking Pad Api - FTMS version for KS-AP-ZF3 and similar devices."""
import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional, TYPE_CHECKING

from bleak.backends.device import BLEDevice

from .ftms_controller import FTMSController, TreadmillData

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

STATUS_LOCK_ON_CMD_SECONDS = 3

_LOGGER = logging.getLogger(__name__)


@dataclass
class WalkingPadStatus:
    """Status data compatible with the original integration's expectations."""
    speed: int = 0  # Raw speed (speed_kmh * 10)
    dist: int = 0   # Raw distance (distance_km * 100)
    time: int = 0   # Elapsed time in seconds
    steps: int = 0  # Step count
    calories: int = 0  # Calories burned


class WalkingPadApi:
    """Walking Pad device API using FTMS protocol.
    
    Uses the Bluetooth Fitness Machine Service (FTMS) standard for
    KS-AP-ZF3 and compatible King Smith walking pads.
    """

    def __init__(
        self,
        name: str,
        ble_device: Optional[BLEDevice],
        address: str,
        hass: "HomeAssistant",
    ) -> None:
        """Create a new walking pad api instance."""
        self._name = name
        self._ble_device = ble_device
        self._address = address
        self._hass = hass
        self._ftms: Optional[FTMSController] = None
        if ble_device:
            self._ftms = FTMSController(ble_device)
            self._ftms.register_data_callback(self._on_ftms_data_update)
            self._ftms.register_disconnect_callback(self._on_disconnect)
        
        self._callbacks: list[Callable] = []
        self._disconnect_callbacks: list[Callable] = []
        self._status_lock = False
        self._last_cmd_time = 0.0

        self._connected = False
        self._moving = False
        self._speed = 0  # Raw speed (multiply by 10 for storage, divide for km/h)
        self._distance = 0  # Raw distance (meters * 0.1 for compatibility)
        self._time = 0
        self._steps = 0
        self._step_cadence = 0.0
        self._calories = 0

        self._last_status: Optional[WalkingPadStatus] = None
        self._last_status_time = 0.0

    def _on_ftms_data_update(self, data: TreadmillData) -> None:
        """Handle FTMS treadmill data updates."""
        # Don't update if we're still running a command
        if (
            self._status_lock
            or time.time() - self._last_cmd_time < STATUS_LOCK_ON_CMD_SECONDS
        ):
            return

        # Convert FTMS data to our internal format
        # Speed: FTMS gives km/h, we store as raw (x10) for compatibility
        self._speed = int(data.speed * 10)
        self._moving = data.speed > 0
        
        # Distance: FTMS gives meters, we store as raw (meters / 10) for compatibility with /100 division
        # Original: distance / 100 = km, so we need _distance in units where /100 gives km
        # FTMS: total_distance is in meters
        # To get km: meters / 1000
        # So for compatibility: _distance = meters / 10, then /100 = meters/1000 = km
        self._distance = data.total_distance // 10
        
        self._time = data.elapsed_time
        self._steps = data.steps
        self._calories = data.total_energy
        
        # Calculate step cadence from FTMS data if available
        if data.step_rate > 0:
            self._step_cadence = float(data.step_rate)
        elif self._moving and self._last_status is not None and self._last_status.time != data.elapsed_time:
            # Calculate from delta
            time_delta = data.elapsed_time - self._last_status.time
            if time_delta > 0:
                steps_delta = data.steps - self._last_status.steps
                self._step_cadence = round((steps_delta / time_delta) * 60, 2)
                if self._step_cadence < 0:
                    self._step_cadence = 0
        else:
            self._step_cadence = 0

        # Create status object for callbacks
        status = WalkingPadStatus(
            speed=self._speed,
            dist=self._distance,
            time=self._time,
            steps=self._steps,
            calories=self._calories,
        )
        
        self._last_status_time = time.time()
        self._last_status = status

        # Notify callbacks
        for callback in self._callbacks:
            try:
                callback(status)
            except Exception as e:
                _LOGGER.error("Error in status callback: %s", e)

    def register_status_callback(self, callback: Callable) -> None:
        """Register a status callback."""
        self._callbacks.append(callback)

    def register_disconnect_callback(self, callback: Callable) -> None:
        """Register a disconnection callback."""
        self._disconnect_callbacks.append(callback)

    def _on_disconnect(self) -> None:
        """Handle disconnection from device."""
        _LOGGER.info("Walking Pad %s disconnected", self._name)
        self._connected = False
        for callback in self._disconnect_callbacks:
            try:
                callback()
            except Exception as e:
                _LOGGER.error("Error in disconnect callback: %s", e)

    @property
    def mac(self) -> str:
        """MAC address."""
        return self._ble_device.address

    @property
    def name(self) -> str:
        """Device name."""
        return self._name

    @property
    def connected(self) -> bool:
        """Connection status."""
        return self._connected and self._ftms is not None and self._ftms.connected

    @property
    def moving(self) -> bool:
        """Whether or not the device is currently moving."""
        return self._moving

    @property
    def speed(self) -> int:
        """The current device speed (raw value, divide by 10 for km/h)."""
        return self._speed

    @property
    def distance(self) -> int:
        """The current distance (raw value, divide by 100 for km)."""
        return self._distance

    @property
    def time(self) -> int:
        """The duration of the current session in seconds."""
        return self._time

    @property
    def steps(self) -> int:
        """The number of steps taken in the current session."""
        return self._steps

    @property
    def step_cadence(self) -> float:
        """The steps cadence in steps per minute."""
        return self._step_cadence

    @property
    def calories(self) -> int:
        """The calories burned in the current session."""
        return self._calories
    
    @property
    def max_speed(self) -> float:
        """Maximum supported speed in km/h."""
        if self._ftms is None:
            return 8.0  # Default max speed
        return self._ftms.max_speed

    async def connect(self) -> None:
        """Connect to the device."""
        # Refresh BLEDevice from HA bluetooth component to get fresh device info
        from homeassistant.components.bluetooth import async_ble_device_from_address
        
        fresh_device = async_ble_device_from_address(self._hass, self._address)
        if fresh_device:
            self._ble_device = fresh_device
            if self._ftms is None:
                self._ftms = FTMSController(fresh_device)
                self._ftms.register_data_callback(self._on_ftms_data_update)
                self._ftms.register_disconnect_callback(self._on_disconnect)
            else:
                self._ftms.update_ble_device(fresh_device)
            _LOGGER.debug("Refreshed BLEDevice for %s", self._name)
        elif self._ble_device is None:
            _LOGGER.warning("Device %s not available for connection", self._name)
            return
        
        self._status_lock = True
        try:
            await self._ftms.connect()
            self._connected = True
            _LOGGER.info("Connected to %s", self._name)
        finally:
            await asyncio.sleep(0.5)
            self._last_cmd_time = time.time()
            self._status_lock = False

    async def disconnect(self) -> None:
        """Disconnect from the device."""
        self._status_lock = True
        try:
            await self._ftms.disconnect()
            self._connected = False
            _LOGGER.info("Disconnected from %s", self._name)
        finally:
            self._last_cmd_time = time.time()
            self._status_lock = False

    async def turn_on(self) -> None:
        """Turn on the device (start the belt)."""
        if not self.connected:
            return

        self._status_lock = True
        try:
            success = await self._ftms.start()
            if success:
                self._moving = True
                _LOGGER.info("Started belt on %s", self._name)
            else:
                _LOGGER.warning("Failed to start belt on %s", self._name)
        finally:
            await asyncio.sleep(0.5)
            self._last_cmd_time = time.time()
            self._status_lock = False

    async def turn_off(self) -> None:
        """Turn off the device (stop the belt)."""
        if not self.connected:
            return

        self._status_lock = True
        try:
            success = await self._ftms.stop()
            if success:
                self._moving = False
                _LOGGER.info("Stopped belt on %s", self._name)
            else:
                _LOGGER.warning("Failed to stop belt on %s", self._name)
        finally:
            await asyncio.sleep(0.5)
            self._last_cmd_time = time.time()
            self._status_lock = False

    async def start_belt(self) -> None:
        """Start the belt."""
        await self.turn_on()

    async def stop_belt(self) -> None:
        """Stop the belt."""
        await self.turn_off()

    async def change_speed(self, speed: int) -> None:
        """Change the speed.
        
        Args:
            speed: Speed in raw units (speed_kmh * 10)
        """
        if not self.connected:
            return

        self._status_lock = True
        try:
            speed_kmh = speed / 10.0
            success = await self._ftms.set_speed(speed_kmh)
            if success:
                self._speed = speed
                _LOGGER.info("Set speed to %.1f km/h on %s", speed_kmh, self._name)
            else:
                _LOGGER.warning("Failed to set speed on %s", self._name)
        finally:
            await asyncio.sleep(0.5)
            self._last_cmd_time = time.time()
            self._status_lock = False

    async def update_state(self) -> None:
        """Update device state.
        
        With FTMS, data comes via notifications so we don't need to poll.
        This method ensures connection and waits briefly for data.
        """
        if not self.connected:
            try:
                await self.connect()
            except Exception as e:
                _LOGGER.warning("Failed to connect to Walking Pad: %s", e)
            return

        # FTMS automatically receives data via notifications
        # Just ensure we're connected
        if self._ftms is None or not self._ftms.connected:
            try:
                await self.connect()
            except Exception as e:
                _LOGGER.warning("Failed to reconnect to Walking Pad: %s", e)
                self._connected = False
