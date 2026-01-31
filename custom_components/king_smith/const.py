"""Constants for the Walkingpad integration."""

DOMAIN = "king_smith"

EVENT_SESSION_START = "king_smith_session_start"
EVENT_SESSION_DONE = "king_smith_session_done"

SESSION_START = "session_start"
SESSION_DONE = "session_done"

# Config options
CONF_REALTIME_SENSORS = "realtime_sensors"
DEFAULT_REALTIME_SENSORS = False  # Disabled by default to reduce database writes

CONF_CALENDAR_ENABLED = "calendar_enabled"
DEFAULT_CALENDAR_ENABLED = True  # Enable calendar logging by default

CONF_CALENDAR_ENTITY = "calendar_entity"
DEFAULT_CALENDAR_ENTITY = "calendar.workout"  # Default calendar entity ID

CONF_CALENDAR_CONFIRM = "calendar_confirm"
DEFAULT_CALENDAR_CONFIRM = True  # Require confirmation before logging to calendar

CONF_NOTIFY_SERVICE = "notify_service"
DEFAULT_NOTIFY_SERVICE = ""  # Empty means use persistent_notification only

# Notification action identifiers
NOTIFICATION_ACTION_SAVE = "KING_SMITH_SAVE_WORKOUT"
NOTIFICATION_ACTION_DISCARD = "KING_SMITH_DISCARD_WORKOUT"
