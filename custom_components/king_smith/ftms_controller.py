"""FTMS (Fitness Machine Service) Controller for KS-AP-ZF3 Walking Pad."""
import asyncio
import logging
import struct
from dataclasses import dataclass
from enum import IntEnum
from typing import Callable, Optional

from bleak import BleakClient
from bleak.backends.device import BLEDevice
from bleak_retry_connector import establish_connection

_LOGGER = logging.getLogger(__name__)

# FTMS Service and Characteristic UUIDs (Bluetooth SIG standard)
FTMS_SERVICE_UUID = "00001826-0000-1000-8000-00805f9b34fb"
FTMS_TREADMILL_DATA_UUID = "00002acd-0000-1000-8000-00805f9b34fb"
FTMS_CONTROL_POINT_UUID = "00002ad9-0000-1000-8000-00805f9b34fb"
FTMS_MACHINE_STATUS_UUID = "00002ada-0000-1000-8000-00805f9b34fb"
FTMS_FEATURE_UUID = "00002acc-0000-1000-8000-00805f9b34fb"
FTMS_TRAINING_STATUS_UUID = "00002ad3-0000-1000-8000-00805f9b34fb"
FTMS_SUPPORTED_SPEED_RANGE_UUID = "00002ad4-0000-1000-8000-00805f9b34fb"


class FTMSControlPointOpCode(IntEnum):
    """FTMS Control Point Operation Codes."""
    REQUEST_CONTROL = 0x00
    RESET = 0x01
    SET_TARGET_SPEED = 0x02
    SET_TARGET_INCLINATION = 0x03
    START_OR_RESUME = 0x07
    STOP_OR_PAUSE = 0x08
    RESPONSE_CODE = 0x80


class FTMSResultCode(IntEnum):
    """FTMS Control Point Result Codes."""
    SUCCESS = 0x01
    NOT_SUPPORTED = 0x02
    INVALID_PARAMETER = 0x03
    OPERATION_FAILED = 0x04
    CONTROL_NOT_PERMITTED = 0x05


class FTMSMachineStatus(IntEnum):
    """FTMS Machine Status values."""
    RESET = 0x01
    STOPPED_OR_PAUSED_BY_USER = 0x02
    STOPPED_BY_SAFETY_KEY = 0x03
    STARTED_OR_RESUMED_BY_USER = 0x04
    TARGET_SPEED_CHANGED = 0x05


@dataclass
class TreadmillData:
    """Parsed treadmill data from FTMS notifications."""
    speed: float = 0.0  # km/h
    average_speed: float = 0.0  # km/h
    total_distance: int = 0  # meters
    inclination: float = 0.0  # percent
    elapsed_time: int = 0  # seconds
    remaining_time: int = 0  # seconds
    total_energy: int = 0  # kcal (calories)
    energy_per_hour: int = 0  # kcal/h
    energy_per_minute: int = 0  # kcal/min
    heart_rate: int = 0  # bpm
    steps: int = 0  # step count
    step_rate: int = 0  # steps per minute
    

class FTMSTreadmillDataFlags(IntEnum):
    """Bit flags for FTMS Treadmill Data characteristic."""
    MORE_DATA = 1 << 0
    AVERAGE_SPEED_PRESENT = 1 << 1
    TOTAL_DISTANCE_PRESENT = 1 << 2
    INCLINATION_PRESENT = 1 << 3
    ELEVATION_GAIN_PRESENT = 1 << 4
    INSTANTANEOUS_PACE_PRESENT = 1 << 5
    AVERAGE_PACE_PRESENT = 1 << 6
    EXPENDED_ENERGY_PRESENT = 1 << 7
    HEART_RATE_PRESENT = 1 << 8
    METABOLIC_EQUIVALENT_PRESENT = 1 << 9
    ELAPSED_TIME_PRESENT = 1 << 10
    REMAINING_TIME_PRESENT = 1 << 11
    FORCE_ON_BELT_PRESENT = 1 << 12
    POWER_OUTPUT_PRESENT = 1 << 13  # KS-AP-ZF3 uses this for steps


def parse_treadmill_data(data: bytes) -> TreadmillData:
    """Parse FTMS Treadmill Data characteristic value.
    
    Based on Bluetooth FTMS specification for Treadmill Data (0x2ACD).
    """
    result = TreadmillData()
    
    if len(data) < 4:
        return result
    
    # First 2 bytes are flags (little-endian)
    flags = struct.unpack_from("<H", data, 0)[0]
    offset = 2
    
    # Instantaneous Speed is always present (uint16, resolution 0.01 km/h)
    if offset + 2 <= len(data):
        raw_speed = struct.unpack_from("<H", data, offset)[0]
        result.speed = raw_speed / 100.0  # Convert to km/h
        offset += 2
    
    # Average Speed (if present)
    if flags & FTMSTreadmillDataFlags.AVERAGE_SPEED_PRESENT:
        if offset + 2 <= len(data):
            raw_avg_speed = struct.unpack_from("<H", data, offset)[0]
            result.average_speed = raw_avg_speed / 100.0
            offset += 2
    
    # Total Distance (if present) - uint24, meters
    if flags & FTMSTreadmillDataFlags.TOTAL_DISTANCE_PRESENT:
        if offset + 3 <= len(data):
            # uint24 little-endian
            result.total_distance = data[offset] | (data[offset + 1] << 8) | (data[offset + 2] << 16)
            offset += 3
    
    # Inclination and Ramp Angle (if present)
    if flags & FTMSTreadmillDataFlags.INCLINATION_PRESENT:
        if offset + 4 <= len(data):
            raw_inclination = struct.unpack_from("<h", data, offset)[0]  # sint16
            result.inclination = raw_inclination / 10.0  # 0.1% resolution
            offset += 4  # inclination (2) + ramp angle (2)
    
    # Elevation Gain (if present)
    if flags & FTMSTreadmillDataFlags.ELEVATION_GAIN_PRESENT:
        offset += 4  # positive (2) + negative (2)
    
    # Instantaneous Pace (if present)
    if flags & FTMSTreadmillDataFlags.INSTANTANEOUS_PACE_PRESENT:
        offset += 1  # uint8
    
    # Average Pace (if present)
    if flags & FTMSTreadmillDataFlags.AVERAGE_PACE_PRESENT:
        offset += 1  # uint8
    
    # Expended Energy (if present) - this is calories!
    if flags & FTMSTreadmillDataFlags.EXPENDED_ENERGY_PRESENT:
        if offset + 5 <= len(data):
            result.total_energy = struct.unpack_from("<H", data, offset)[0]  # Total energy (kcal)
            result.energy_per_hour = struct.unpack_from("<H", data, offset + 2)[0]  # Energy per hour
            result.energy_per_minute = data[offset + 4]  # Energy per minute
            offset += 5
    
    # Heart Rate (if present)
    if flags & FTMSTreadmillDataFlags.HEART_RATE_PRESENT:
        if offset + 1 <= len(data):
            result.heart_rate = data[offset]
            offset += 1
    
    # Metabolic Equivalent (if present)
    if flags & FTMSTreadmillDataFlags.METABOLIC_EQUIVALENT_PRESENT:
        offset += 1  # uint8
    
    # Elapsed Time (if present)
    if flags & FTMSTreadmillDataFlags.ELAPSED_TIME_PRESENT:
        if offset + 2 <= len(data):
            result.elapsed_time = struct.unpack_from("<H", data, offset)[0]
            offset += 2
    
    # Remaining Time (if present)
    if flags & FTMSTreadmillDataFlags.REMAINING_TIME_PRESENT:
        if offset + 2 <= len(data):
            result.remaining_time = struct.unpack_from("<H", data, offset)[0]
            offset += 2
    
    # Check for step count - some devices include this in Force on Belt field
    # or as extended data. Based on your device's data, steps appear at the end.
    # Let's try to parse remaining bytes as steps if present
    if flags & FTMSTreadmillDataFlags.FORCE_ON_BELT_PRESENT:
        if offset + 4 <= len(data):
            # This might be step count on KS devices
            result.steps = struct.unpack_from("<H", data, offset)[0]
            offset += 2
            # Next might be step rate
            if offset + 2 <= len(data):
                result.step_rate = struct.unpack_from("<H", data, offset)[0]
                offset += 2
    
    # KS-AP-ZF3 uses Power Output field (bit 13) for steps
    if flags & FTMSTreadmillDataFlags.POWER_OUTPUT_PRESENT:
        if offset + 2 <= len(data):
            result.steps = struct.unpack_from("<H", data, offset)[0]
            offset += 2
    
    return result


class FTMSController:
    """Controller for FTMS-based treadmills like KS-AP-ZF3."""
    
    def __init__(self, ble_device: BLEDevice) -> None:
        """Initialize the FTMS controller."""
        self._ble_device = ble_device
        self._client: Optional[BleakClient] = None
        self._connected = False
        self._has_control = False
        
        # Current state
        self._treadmill_data = TreadmillData()
        self._machine_status: int = 0
        self._training_running = False
        
        # Callbacks
        self._data_callbacks: list[Callable[[TreadmillData], None]] = []
        self._status_callbacks: list[Callable[[int], None]] = []
        self._disconnect_callbacks: list[Callable[[], None]] = []
        
        # Control point response event
        self._cp_response_event = asyncio.Event()
        self._cp_response_code: Optional[int] = None
        
        # Speed range
        self._min_speed: float = 0.0
        self._max_speed: float = 8.0  # Default, will be updated from device
        self._speed_increment: float = 0.1
        
    @property
    def address(self) -> str:
        """Return the device address."""
        return self._ble_device.address
    
    @property
    def connected(self) -> bool:
        """Return connection status."""
        return self._connected and self._client is not None and self._client.is_connected
    
    @property
    def speed(self) -> float:
        """Current speed in km/h."""
        return self._treadmill_data.speed
    
    @property
    def distance(self) -> int:
        """Total distance in meters."""
        return self._treadmill_data.total_distance
    
    @property
    def elapsed_time(self) -> int:
        """Elapsed time in seconds."""
        return self._treadmill_data.elapsed_time
    
    @property
    def steps(self) -> int:
        """Step count."""
        return self._treadmill_data.steps
    
    @property
    def calories(self) -> int:
        """Calories burned (kcal)."""
        return self._treadmill_data.total_energy
    
    @property
    def step_rate(self) -> int:
        """Steps per minute."""
        return self._treadmill_data.step_rate
    
    @property
    def heart_rate(self) -> int:
        """Heart rate in BPM."""
        return self._treadmill_data.heart_rate
    
    @property
    def inclination(self) -> float:
        """Inclination in percent."""
        return self._treadmill_data.inclination
    
    @property
    def is_running(self) -> bool:
        """Whether the belt is running."""
        return self._treadmill_data.speed > 0
    
    @property
    def max_speed(self) -> float:
        """Maximum supported speed."""
        return self._max_speed
    
    @property
    def min_speed(self) -> float:
        """Minimum supported speed."""
        return self._min_speed
    
    def register_data_callback(self, callback: Callable[[TreadmillData], None]) -> None:
        """Register a callback for treadmill data updates."""
        self._data_callbacks.append(callback)
    
    def register_status_callback(self, callback: Callable[[int], None]) -> None:
        """Register a callback for machine status updates."""
        self._status_callbacks.append(callback)

    def register_disconnect_callback(self, callback: Callable[[], None]) -> None:
        """Register a callback for disconnection events."""
        self._disconnect_callbacks.append(callback)

    def _on_disconnect(self, client: BleakClient) -> None:
        """Handle disconnection from device."""
        _LOGGER.info("Disconnected from %s", self._ble_device.address)
        self._connected = False
        self._has_control = False
        for callback in self._disconnect_callbacks:
            try:
                callback()
            except Exception as e:
                _LOGGER.error("Error in disconnect callback: %s", e)

    def update_ble_device(self, ble_device: BLEDevice) -> None:
        """Update the BLE device reference (for reconnection with fresh device info)."""
        self._ble_device = ble_device
        _LOGGER.debug("Updated BLE device for %s", ble_device.address)
    
    def _handle_treadmill_data(self, sender, data: bytearray) -> None:
        """Handle incoming treadmill data notifications."""
        try:
            self._treadmill_data = parse_treadmill_data(bytes(data))
            _LOGGER.debug(
                "Treadmill data: speed=%.2f, distance=%d, time=%d, steps=%d, calories=%d",
                self._treadmill_data.speed,
                self._treadmill_data.total_distance,
                self._treadmill_data.elapsed_time,
                self._treadmill_data.steps,
                self._treadmill_data.total_energy,
            )
            for callback in self._data_callbacks:
                try:
                    callback(self._treadmill_data)
                except Exception as e:
                    _LOGGER.error("Error in data callback: %s", e)
        except Exception as e:
            _LOGGER.error("Error parsing treadmill data: %s", e)
    
    def _handle_machine_status(self, sender, data: bytearray) -> None:
        """Handle machine status notifications."""
        if len(data) >= 1:
            self._machine_status = data[0]
            _LOGGER.debug("Machine status: %d", self._machine_status)
            for callback in self._status_callbacks:
                try:
                    callback(self._machine_status)
                except Exception as e:
                    _LOGGER.error("Error in status callback: %s", e)
    
    def _handle_control_point(self, sender, data: bytearray) -> None:
        """Handle control point indication responses."""
        if len(data) >= 3 and data[0] == FTMSControlPointOpCode.RESPONSE_CODE:
            request_opcode = data[1]
            result_code = data[2]
            _LOGGER.debug(
                "Control point response: opcode=%d, result=%d",
                request_opcode, result_code
            )
            self._cp_response_code = result_code
            self._cp_response_event.set()
    
    async def connect(self) -> None:
        """Connect to the device."""
        if self._connected:
            return
        
        _LOGGER.info("Connecting to %s", self._ble_device.address)
        try:
            self._client = await establish_connection(
                BleakClient,
                self._ble_device,
                self._ble_device.address,
                disconnected_callback=self._on_disconnect,
                max_attempts=3,
            )
        except Exception as e:
            _LOGGER.error(
                "Failed to establish connection to %s: %s. "
                "If using ESPHome proxy, ensure 'active: true' is set and connection slots are available.",
                self._ble_device.address,
                e,
            )
            raise
        self._connected = True
        
        # Read supported speed range
        try:
            speed_range_data = await self._client.read_gatt_char(FTMS_SUPPORTED_SPEED_RANGE_UUID)
            if len(speed_range_data) >= 6:
                self._min_speed = struct.unpack_from("<H", speed_range_data, 0)[0] / 100.0
                self._max_speed = struct.unpack_from("<H", speed_range_data, 2)[0] / 100.0
                self._speed_increment = struct.unpack_from("<H", speed_range_data, 4)[0] / 100.0
                _LOGGER.info(
                    "Speed range: %.2f - %.2f km/h (increment: %.2f)",
                    self._min_speed, self._max_speed, self._speed_increment
                )
        except Exception as e:
            _LOGGER.warning("Could not read speed range: %s", e)
        
        # Subscribe to notifications
        await self._client.start_notify(FTMS_TREADMILL_DATA_UUID, self._handle_treadmill_data)
        await self._client.start_notify(FTMS_MACHINE_STATUS_UUID, self._handle_machine_status)
        await self._client.start_notify(FTMS_CONTROL_POINT_UUID, self._handle_control_point)
        
        _LOGGER.info("Connected and subscribed to notifications")
    
    async def disconnect(self) -> None:
        """Disconnect from the device."""
        if self._client and self._client.is_connected:
            try:
                await self._client.stop_notify(FTMS_TREADMILL_DATA_UUID)
                await self._client.stop_notify(FTMS_MACHINE_STATUS_UUID)
                await self._client.stop_notify(FTMS_CONTROL_POINT_UUID)
            except Exception:
                pass
            await self._client.disconnect()
        self._connected = False
        self._has_control = False
        _LOGGER.info("Disconnected")
    
    async def _send_control_point(self, data: bytes, timeout: float = 5.0) -> bool:
        """Send a control point command and wait for response."""
        if not self.connected:
            raise RuntimeError("Not connected")
        
        self._cp_response_event.clear()
        self._cp_response_code = None
        
        await self._client.write_gatt_char(FTMS_CONTROL_POINT_UUID, data)
        
        try:
            await asyncio.wait_for(self._cp_response_event.wait(), timeout)
            return self._cp_response_code == FTMSResultCode.SUCCESS
        except asyncio.TimeoutError:
            _LOGGER.warning("Control point response timeout")
            return False
    
    async def request_control(self) -> bool:
        """Request control of the treadmill."""
        result = await self._send_control_point(bytes([FTMSControlPointOpCode.REQUEST_CONTROL]))
        self._has_control = result
        return result
    
    async def start(self) -> bool:
        """Start or resume the treadmill."""
        if not self._has_control:
            if not await self.request_control():
                _LOGGER.error("Failed to get control")
                return False
        return await self._send_control_point(bytes([FTMSControlPointOpCode.START_OR_RESUME]))
    
    async def stop(self) -> bool:
        """Stop the treadmill."""
        if not self._has_control:
            if not await self.request_control():
                return False
        # 0x08 with param 0x01 = stop, 0x02 = pause
        return await self._send_control_point(bytes([FTMSControlPointOpCode.STOP_OR_PAUSE, 0x01]))
    
    async def pause(self) -> bool:
        """Pause the treadmill."""
        if not self._has_control:
            if not await self.request_control():
                return False
        return await self._send_control_point(bytes([FTMSControlPointOpCode.STOP_OR_PAUSE, 0x02]))
    
    async def set_speed(self, speed_kmh: float) -> bool:
        """Set target speed in km/h."""
        if not self._has_control:
            if not await self.request_control():
                return False
        
        # Clamp speed to valid range
        speed_kmh = max(self._min_speed, min(self._max_speed, speed_kmh))
        
        # Convert to uint16 (resolution 0.01 km/h)
        speed_raw = int(speed_kmh * 100)
        data = bytes([FTMSControlPointOpCode.SET_TARGET_SPEED]) + struct.pack("<H", speed_raw)
        return await self._send_control_point(data)
    
    async def reset(self) -> bool:
        """Reset the treadmill workout data."""
        if not self._has_control:
            if not await self.request_control():
                return False
        return await self._send_control_point(bytes([FTMSControlPointOpCode.RESET]))
