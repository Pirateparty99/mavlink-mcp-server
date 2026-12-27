import logging
import os
import threading
import time

from pymavlink import mavutil

logger = logging.getLogger(__name__)

# A pymavlink address, such as a serial device or "udpin:0.0.0.0:14550"
MAVLINK_CONNECTION = os.environ.get("MAVLINK_CONNECTION", "/dev/flight_controller")

# PX4 sends one heartbeat per second
HEARTBEAT_MAX_AGE_S = 5.0
RECONNECT_DELAY_S = 2.0


class FlightController:
    """Listens to a MAVLink connection and keeps the latest message of each type.

    This only receives. It never sends anything to the flight controller.
    """

    def __init__(self, address: str) -> None:
        self.address = address
        self._changed = threading.Condition()  # uses an RLock, so methods can nest
        self._messages = {}  # message type -> (time received, message)
        self._source = None  # (system ID, component ID) of the autopilot
        self._error = None
        self._thread = None

    def start(self) -> None:
        """Start listening in the background, if not already started."""
        with self._changed:
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name="mavlink", daemon=True)
                self._thread.start()

    def latest(self, message_type: str, max_age: float):
        """Return the latest message of a type and its age in seconds, or None if there is no recent one."""
        with self._changed:
            received, message = self._messages.get(message_type, (0.0, None))
        age = time.monotonic() - received
        return (message, age) if message is not None and age <= max_age else None

    def wait_heartbeat(self, timeout: float):
        """Return a recent heartbeat, waiting for one if needed. Raises ConnectionError on timeout."""
        self.start()
        with self._changed:
            heartbeat = self._changed.wait_for(lambda: self.latest("HEARTBEAT", HEARTBEAT_MAX_AGE_S), timeout)
            if heartbeat is None:
                raise ConnectionError(self._error or f"No heartbeat received on {self.address}")
            return heartbeat[0]

    def _run(self) -> None:
        while True:
            connection = None
            try:
                connection = mavutil.mavlink_connection(self.address)
                logger.info("Listening for MAVLink on %s", self.address)
                with self._changed:
                    self._error = None
                while True:
                    message = connection.recv_match(blocking=True, timeout=1.0)
                    if message is not None:
                        self._store(message)
            except Exception as error:
                with self._changed:
                    if self._error is None:  # log once, not on every retry
                        logger.warning("MAVLink connection failed, retrying: %s", error)
                    self._error = f"Cannot read from {self.address}: {error}"
                    self._messages.clear()
                    self._source = None
            finally:
                if connection is not None:
                    connection.close()
            time.sleep(RECONNECT_DELAY_S)

    def _store(self, message) -> None:
        source = (message.get_srcSystem(), message.get_srcComponent())
        with self._changed:
            # Follow the first autopilot seen, and ignore other vehicles, ground
            # stations and peripherals on the same link
            if (
                self._source is None
                and message.get_type() == "HEARTBEAT"
                and message.autopilot != mavutil.mavlink.MAV_AUTOPILOT_INVALID
            ):
                self._source = source
            if source == self._source:
                self._messages[message.get_type()] = (time.monotonic(), message)
                self._changed.notify_all()


# Shared connection, since only one process can use a serial port at a time
flight_controller = FlightController(MAVLINK_CONNECTION)
