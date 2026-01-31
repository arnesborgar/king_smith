# King Smith KS-AP-ZF3 Walking Pad Integration for Home Assistant

Custom Home Assistant integration for the King Smith KS-AP-ZF3 walking pad using Bluetooth FTMS (Fitness Machine Service) protocol.

## Features

- **Last Session Sensors** - Distance, duration, steps, calories, and average speed from your most recent workout
- **Calendar Integration** - Automatically log workouts to Home Assistant's Local Calendar
- **Device Control** - Start/stop the treadmill and adjust speed
- **Session Events** - Fire events on session start/end for automations
- **ESPHome Bluetooth Proxy Support** - Works with remote Bluetooth proxies

## Requirements

- Home Assistant 2023.8 or newer
- Bluetooth adapter or ESPHome Bluetooth Proxy
- King Smith KS-AP-ZF3 walking pad (or compatible KS-AP-* model)

## Installation

1. Copy the `custom_components/king_smith` folder to your Home Assistant `config/custom_components/` directory
2. Restart Home Assistant
3. The device should auto-discover via Bluetooth, or manually add via **Settings → Devices & Services → Add Integration → King Smith**

## Configuration

After adding the integration, click **Configure** to access options:

| Option | Default | Description |
|--------|---------|-------------|
| Real-time Sensors | Off | Enable live speed/distance/time sensors (updates every second) |
| Calendar Logging | On | Log completed workouts to a calendar |
| Calendar Entity | `calendar.workout` | The calendar entity ID for workout logging |

### Calendar Setup

To use calendar logging:
1. Add the **Local Calendar** integration: **Settings → Devices & Services → Add Integration → Local Calendar**
2. Name it "Workout" (creates `calendar.workout`)
3. Enable calendar logging in King Smith options

## Sensors

### Last Session (persist across restarts)

| Sensor | Unit | Description |
|--------|------|-------------|
| Last Session Distance | m | Distance walked in last workout |
| Last Session Duration | min | Duration of last workout |
| Last Session Steps | steps | Steps taken in last workout |
| Last Session Calories | kcal | Calories burned in last workout |
| Last Session Avg Speed | km/h | Average speed of last workout |

### Real-time (optional, disabled by default)

| Sensor | Unit | Description |
|--------|------|-------------|
| Speed | km/h | Current walking speed |
| Distance | m | Current session distance |
| Time | s | Current session elapsed time |
| Steps | steps | Current session step count |

## Events

The integration fires events for automations:

### `king_smith_session_done`
Fired when a workout ends. Event data includes:
- `duration` - Session duration in seconds
- `dist` - Distance in km
- `steps` - Step count
- `calories` - Calories burned
- `avg_speed` - Average speed in km/h
- `start_time` / `end_time` - ISO timestamps

### `king_smith_session_start`
Fired when a workout begins.

## Device Triggers

Available triggers for automations:
- Session Started
- Session Ended

## Technical Details

### Protocol
This integration uses the Bluetooth FTMS (Fitness Machine Service) standard:
- Service UUID: `0x1826`
- Treadmill Data: `0x2ACD` (notifications)
- Control Point: `0x2AD9` (commands)

### Data Format
The KS-AP-ZF3 uses flags `0x2484` indicating:
- Instantaneous speed (km/h × 100)
- Total distance (meters)
- Total energy (kcal)
- Elapsed time (seconds)
- Step count (in power output field)

## Troubleshooting

### Device not discovered
- Ensure the walking pad is powered on (even in standby)
- Check that your Bluetooth proxy is in range and connected
- Try adding manually with the device's MAC address (find it in your Bluetooth scanner or ESPHome logs)

### Config flow error
- Delete `__pycache__` folder in `custom_components/king_smith/`
- Perform a full Home Assistant restart (not just reload)

### Calendar events not created
- Ensure Local Calendar integration is installed
- Verify the calendar entity ID matches your configuration
- Check Home Assistant logs for errors

## License

MIT License - See LICENSE file for details.
