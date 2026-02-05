"""The Walking Pad Coordinator."""
from datetime import datetime, timedelta, timezone
import logging
import time


from homeassistant.const import (
    ATTR_DEVICE_ID,
    ATTR_DOMAIN,
)

from homeassistant.core import CALLBACK_TYPE, HassJob, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import (
    DOMAIN,
    EVENT_SESSION_START,
    EVENT_SESSION_DONE,
    CONF_CALENDAR_ENABLED,
    DEFAULT_CALENDAR_ENABLED,
    CONF_CALENDAR_ENTITY,
    DEFAULT_CALENDAR_ENTITY,
    CONF_CALENDAR_CONFIRM,
    DEFAULT_CALENDAR_CONFIRM,
    CONF_NOTIFY_SERVICE,
    DEFAULT_NOTIFY_SERVICE,
    NOTIFICATION_ACTION_SAVE,
    NOTIFICATION_ACTION_DISCARD,
)
from .walking_pad_ftms import WalkingPadApi, WalkingPadStatus

_LOGGER = logging.getLogger(__name__)

NEVER_TIME = -86400.0
DEBOUNCE_SECONDS = 1.0
SCAN_INTERVAL = timedelta(seconds=30)


class WalkingPadCoordinator(DataUpdateCoordinator[None]):
    """Data coordinator for receiving Walking Pad updates."""

    def __init__(
        self,
        hass: HomeAssistant,
        walking_pad_api: WalkingPadApi,
        device_id: str,
        options: dict = None,
    ) -> None:
        """Initialise the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=SCAN_INTERVAL,
        )
        self._device_id = device_id
        self._options = options or {}
        self._last_status = None
        self._last_session = {}
        self._pending_session = None  # Session awaiting confirmation
        self._walking_pad_api = walking_pad_api
        self._walking_pad_api.register_status_callback(self._async_handle_update)
        self._walking_pad_api.register_status_callback(self._create_events)
        self._walking_pad_api.register_disconnect_callback(self._async_handle_disconnect)
        self.connected = self._walking_pad_api.connected
        self._last_update_time = NEVER_TIME
        self._debounce_cancel: CALLBACK_TYPE | None = None
        self._debounced_update_job = HassJob(
            self._async_handle_debounced_update,
            f"Walking Pad {walking_pad_api.mac} BLE debounced update",
        )

    @property
    def has_pending_session(self) -> bool:
        """Return True if there's a pending session awaiting confirmation."""
        return self._pending_session is not None

    @property
    def pending_session(self) -> dict | None:
        """Return the pending session data."""
        return self._pending_session

    async def _async_update_data(self) -> None:
        """Fetch data from the Walking Pad.
        
        This is called periodically to maintain the BLE connection
        and ensure we're receiving notifications.
        """
        try:
            await self._walking_pad_api.update_state()
            self.connected = self._walking_pad_api.connected
        except Exception as e:
            _LOGGER.warning("Error updating Walking Pad state: %s", e)
            self.connected = False

    @callback
    def _create_events(self, status: WalkingPadStatus) -> None:
        """Handle events for a Walking session."""
        if self._last_status is None:
            self._last_status = status
            return

        # Session has ended when time / duration is lower then before
        if self._last_status.time > 0 and self._last_status.time > status.time:
            # create last session info
            self._last_session = {
                "start_time": datetime.fromtimestamp(
                    time.time() - self._last_status.time, timezone.utc
                ),
                "end_time": datetime.fromtimestamp(time.time(), timezone.utc),
                "duration": self._last_status.time,
                "steps": self._last_status.steps,
                "dist": self._last_status.dist / 100,
                "calories": self._last_status.calories,
                "avg_step_cadence": (self._last_status.steps / (float(self._last_status.time)/60)),
                "avg_speed": (
                    float(self._last_status.dist / 100)
                    / (float(self._last_status.time) / 3600.0)
                ),
            }

            # create event
            data = {
                "identifiers": {(DOMAIN, self._walking_pad_api.mac)},
                ATTR_DEVICE_ID: self._device_id,
                ATTR_DOMAIN: DOMAIN,
                **self._last_session,
            }
            self.hass.bus.fire(EVENT_SESSION_DONE, data)

            # Handle calendar event - either auto-save or require confirmation
            self._handle_session_complete()
        elif self._last_status.time == 0 and status.time > 0:
            # create event
            data = {
                "identifiers": {(DOMAIN, self._walking_pad_api.mac)},
                ATTR_DEVICE_ID: self._device_id,
                ATTR_DOMAIN: DOMAIN,
                "start_time": datetime.fromtimestamp(time.time(), timezone.utc),
            }
            self.hass.bus.fire(EVENT_SESSION_START, data)

        self._last_status = status

    def _handle_session_complete(self) -> None:
        """Handle a completed workout session."""
        calendar_enabled = self._options.get(CONF_CALENDAR_ENABLED, DEFAULT_CALENDAR_ENABLED)
        if not calendar_enabled:
            return

        confirm_required = self._options.get(CONF_CALENDAR_CONFIRM, DEFAULT_CALENDAR_CONFIRM)
        
        if confirm_required:
            # Store session as pending and notify user
            self._pending_session = self._last_session.copy()
            self._send_workout_notification()
            # Update entities (button becomes available)
            self.async_set_updated_data(None)
        else:
            # Auto-save to calendar
            self._create_calendar_event(self._last_session)

    def _send_workout_notification(self) -> None:
        """Send a notification about the completed workout."""
        session = self._pending_session
        if not session:
            return
            
        duration_mins = round(session.get("duration", 0) / 60, 1)
        distance_km = round(session.get("dist", 0), 2)
        steps = session.get("steps", 0)
        calories = session.get("calories", 0)
        
        message = (
            f"Duration: {duration_mins} min | Distance: {distance_km} km\n"
            f"Steps: {steps} | Calories: {calories} kcal"
        )
        
        # Send persistent notification (for HA UI)
        self.hass.async_create_task(
            self.hass.services.async_call(
                "persistent_notification",
                "create",
                {
                    "title": "Workout Complete - Press Save Workout button",
                    "message": message,
                    "notification_id": f"king_smith_workout_{self._device_id}",
                },
            )
        )
        
        # Send mobile notification with actions if configured
        notify_service = self._options.get(CONF_NOTIFY_SERVICE, DEFAULT_NOTIFY_SERVICE)
        if notify_service:
            self.hass.async_create_task(
                self.hass.services.async_call(
                    "notify",
                    notify_service,
                    {
                        "title": "Workout Complete",
                        "message": message,
                        "data": {
                            "tag": f"king_smith_workout_{self._device_id}",
                            "actions": [
                                {
                                    "action": NOTIFICATION_ACTION_SAVE,
                                    "title": "Save Workout",
                                },
                                {
                                    "action": NOTIFICATION_ACTION_DISCARD,
                                    "title": "Discard",
                                },
                            ],
                        },
                    },
                )
            )
        _LOGGER.info("Sent workout completion notification")

    async def save_pending_session(self) -> None:
        """Save the pending session to calendar and Endurain, then clear it."""
        if not self._pending_session:
            _LOGGER.warning("No pending session to save")
            return
        
        session_to_save = self._pending_session
        self._pending_session = None
        
        _LOGGER.info("Saving workout session: %s", session_to_save)
        
        # Save to calendar
        self._create_calendar_event(session_to_save)
        
        # Dismiss the notification
        await self.hass.services.async_call(
            "persistent_notification",
            "dismiss",
            {"notification_id": f"king_smith_workout_{self._device_id}"},
        )
        
        # Update entities (button becomes unavailable)
        self.async_set_updated_data(None)
        _LOGGER.info("Saved pending workout")

    def discard_pending_session(self) -> None:
        """Discard the pending session without saving."""
        self._pending_session = None
        self.hass.async_create_task(
            self.hass.services.async_call(
                "persistent_notification",
                "dismiss",
                {"notification_id": f"king_smith_workout_{self._device_id}"},
            )
        )
        self.async_set_updated_data(None)
        _LOGGER.info("Discarded pending workout")

    def _create_calendar_event(self, session: dict) -> None:
        """Create a calendar event for the completed workout."""
        # Check if calendar logging is enabled
        calendar_enabled = self._options.get(CONF_CALENDAR_ENABLED, DEFAULT_CALENDAR_ENABLED)
        if not calendar_enabled:
            return

        calendar_entity = self._options.get(CONF_CALENDAR_ENTITY, DEFAULT_CALENDAR_ENTITY)
        
        # Build event details
        duration_mins = round(session.get("duration", 0) / 60, 1)
        distance_km = round(session.get("dist", 0), 2)
        steps = session.get("steps", 0)
        calories = session.get("calories", 0)
        avg_speed = round(session.get("avg_speed", 0), 2)
        
        # Event title and description
        summary = f"Walking Workout - {duration_mins} min"
        description = (
            f"Duration: {duration_mins} minutes\n"
            f"Distance: {distance_km} km\n"
            f"Steps: {steps}\n"
            f"Calories: {calories} kcal\n"
            f"Avg Speed: {avg_speed} km/h"
        )
        
        start_time = session.get("start_time")
        end_time = session.get("end_time")
        
        if not start_time or not end_time:
            _LOGGER.warning("Cannot create calendar event: missing start/end time")
            return
        
        # Call the calendar.create_event service
        self.hass.async_create_task(
            self.hass.services.async_call(
                "calendar",
                "create_event",
                {
                    "entity_id": calendar_entity,
                    "summary": summary,
                    "description": description,
                    "start_date_time": start_time.isoformat(),
                    "end_date_time": end_time.isoformat(),
                },
            )
        )
        _LOGGER.info("Created calendar event for workout: %s", summary)

    @callback
    def _async_handle_debounced_update(self, _now: datetime) -> None:
        """Handle debounced update."""
        self._debounce_cancel = None
        self._last_update_time = time.monotonic()
        self.async_set_updated_data(None)

    @callback
    def _async_handle_update(self, status: WalkingPadStatus) -> None:
        """Just trigger the callbacks."""
        self.connected = True
        previous_last_updated_time = self._last_update_time
        self._last_update_time = time.monotonic()
        if self._last_update_time - previous_last_updated_time >= DEBOUNCE_SECONDS:
            self.async_set_updated_data(None)
            return
        if self._debounce_cancel is None:
            self._debounce_cancel = async_call_later(
                self.hass, DEBOUNCE_SECONDS, self._debounced_update_job
            )

    @callback
    def _async_handle_disconnect(self) -> None:
        """Trigger the callbacks for disconnected."""
        self.connected = False
        self.async_update_listeners()

    async def async_shutdown(self) -> None:
        """Shutdown the coordinator."""
        if self._debounce_cancel is not None:
            self._debounce_cancel()
            self._debounce_cancel = None
        await super().async_shutdown()
