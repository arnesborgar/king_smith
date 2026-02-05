"""The Walkingpad integration."""
from __future__ import annotations
import logging


from homeassistant.config_entries import ConfigEntry
from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import (
    async_register_callback,
    BluetoothChange,
    BluetoothCallbackMatcher,
    BluetoothScanningMode,
    BluetoothServiceInfoBleak,
)
from homeassistant.const import Platform, CONF_NAME, CONF_MAC
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady

from .const import DOMAIN, NOTIFICATION_ACTION_SAVE, NOTIFICATION_ACTION_DISCARD
from .coordinator import WalkingPadCoordinator
from .walking_pad_ftms import WalkingPadApi

PLATFORMS: list[Platform] = [Platform.SWITCH, Platform.NUMBER, Platform.SENSOR, Platform.BUTTON]

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Walkingpad from a config entry."""
    hass.data.setdefault(DOMAIN, {})
    address = entry.data.get(CONF_MAC)

    # Check if any HA scanner available
    count_scanners = bluetooth.async_scanner_count(hass, connectable=True)
    if count_scanners < 1:
        raise ConfigEntryNotReady(
            "No bluetooth scanner detected. "
            "Enable the bluetooth integration or ensure an esphome device "
            "is running as a bluetooth proxy"
        )

    # Get initial BLE device (may be None if device is off)
    ble_device = bluetooth.async_ble_device_from_address(
        hass, address, connectable=True
    )

    name = entry.data.get(CONF_NAME) or DOMAIN
    walking_pad = WalkingPadApi(name, ble_device, address, hass)

    # Try to connect if device is available
    if ble_device is not None:
        try:
            await walking_pad.connect()
            _LOGGER.info("Connected to Walking Pad: %s", name)
        except Exception as e:
            _LOGGER.warning("Initial connection to Walking Pad failed: %s. Will retry on poll.", e)
    else:
        _LOGGER.info("Walking Pad %s not currently available, will connect when discovered", address)

    hass.data[DOMAIN][entry.entry_id] = {
        "device": walking_pad,
        "coordinator": WalkingPadCoordinator(hass, walking_pad, entry.entry_id, dict(entry.options)),
    }
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Register Bluetooth discovery callback to detect when device becomes available
    @callback
    def _async_on_bluetooth_event(
        service_info: BluetoothServiceInfoBleak,
        change: BluetoothChange,
    ) -> None:
        """Handle Bluetooth discovery event for this device."""
        if change == BluetoothChange.ADVERTISEMENT:
            if not walking_pad.connected:
                _LOGGER.info(
                    "Walking Pad %s discovered via Bluetooth (source: %s), attempting connection",
                    service_info.address,
                    service_info.source,
                )
                # Small delay to let ESPHome proxy fully register the device
                async def _delayed_connect():
                    import asyncio
                    await asyncio.sleep(1.0)
                    if not walking_pad.connected:
                        try:
                            await walking_pad.connect()
                        except Exception as e:
                            _LOGGER.warning("Connection attempt failed: %s", e)
                
                hass.async_create_task(_delayed_connect())

    entry.async_on_unload(
        async_register_callback(
            hass,
            _async_on_bluetooth_event,
            BluetoothCallbackMatcher(address=address),
            BluetoothScanningMode.ACTIVE,
        )
    )
    _LOGGER.debug("Registered Bluetooth discovery callback for %s", address)

    # Set up mobile notification action handler
    coordinator = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    
    @callback
    def handle_notification_action(event):
        """Handle mobile app notification action."""
        action = event.data.get("action")
        _LOGGER.debug("Received notification action: %s", action)
        
        if action == NOTIFICATION_ACTION_SAVE:
            _LOGGER.info("Mobile notification: Save Workout pressed")
            hass.async_create_task(coordinator.save_pending_session())
        elif action == NOTIFICATION_ACTION_DISCARD:
            _LOGGER.info("Mobile notification: Discard pressed")
            coordinator.discard_pending_session()
    
    # Listen for mobile_app notification actions
    entry.async_on_unload(
        hass.bus.async_listen("mobile_app_notification_action", handle_notification_action)
    )

    # Reload when options change (e.g., real-time sensors toggle)
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    # Disconnect from the device
    try:
        walking_pad = hass.data[DOMAIN][entry.entry_id]["device"]
        await walking_pad.disconnect()
    except Exception as e:
        _LOGGER.warning("Error disconnecting from Walking Pad: %s", e)

    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id)

    bluetooth.async_rediscover_address(hass, entry.data.get(CONF_MAC))

    return unload_ok

async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload config entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)
