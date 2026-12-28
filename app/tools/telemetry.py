import math

from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field
from pymavlink import mavutil

from flight_controller import flight_controller
from mcp_instance import mcp

HEARTBEAT_WAIT_S = 5.0
# PX4 sends some messages only every 5 to 10 seconds on slow links
MAX_AGE_S = 15.0


class Reading(BaseModel):
    age_s: float = Field(description="Seconds since this was received")


class Battery(Reading):
    voltage_v: float | None
    current_a: float | None
    remaining_percent: int | None


class Gps(Reading):
    fix: str = Field(description="NO_GPS and NO_FIX mean that there is no position from GPS")
    satellites: int | None


class Position(Reading):
    latitude_deg: float
    longitude_deg: float
    altitude_msl_m: float
    altitude_above_home_m: float


class Attitude(Reading):
    roll_deg: float | None
    pitch_deg: float | None
    yaw_deg: float | None = Field(description="0 is north, 90 is east")


class Motion(Reading):
    ground_speed_m_s: float | None
    air_speed_m_s: float | None
    climb_rate_m_s: float | None
    altitude_msl_m: float | None


class Telemetry(BaseModel):
    system_id: int
    vehicle_type: str
    autopilot: str
    armed: bool
    flight_mode: str
    system_status: str
    battery: Battery | None
    gps: Gps | None
    position: Position | None
    attitude: Attitude | None
    motion: Motion | None


def _enum_name(enum: str, value: int) -> str:
    entry = mavutil.mavlink.enums[enum].get(value)
    return entry.name.removeprefix(f"{enum}_") if entry else f"UNKNOWN_{value}"


def _number(value: float, digits: int = 2) -> float | None:
    """Round a value, or return None for the NaN that MAVLink uses for "unknown"."""
    return round(value, digits) if math.isfinite(value) else None


def _known(value: int, unknown: int, scale: float = 1):
    """Scale a value, or return None if it is the message's "unknown" value."""
    return None if value == unknown else value / scale if scale != 1 else value


def _battery() -> Battery | None:
    if (latest := flight_controller.latest("SYS_STATUS", MAX_AGE_S)) is None:
        return None
    message, age = latest
    return Battery(
        age_s=round(age, 1),
        voltage_v=_known(message.voltage_battery, 65535, 1000),
        current_a=_known(message.current_battery, -1, 100),
        remaining_percent=_known(message.battery_remaining, -1),
    )


def _gps() -> Gps | None:
    if (latest := flight_controller.latest("GPS_RAW_INT", MAX_AGE_S)) is None:
        return None
    message, age = latest
    return Gps(
        age_s=round(age, 1),
        fix=_enum_name("GPS_FIX_TYPE", message.fix_type),
        satellites=_known(message.satellites_visible, 255),
    )


def _position() -> Position | None:
    # Not GPS_RAW_INT, because it can hold old coordinates when there is no fix
    if (latest := flight_controller.latest("GLOBAL_POSITION_INT", MAX_AGE_S)) is None:
        return None
    message, age = latest
    return Position(
        age_s=round(age, 1),
        latitude_deg=message.lat / 1e7,
        longitude_deg=message.lon / 1e7,
        altitude_msl_m=message.alt / 1000,
        altitude_above_home_m=message.relative_alt / 1000,
    )


def _attitude() -> Attitude | None:
    if (latest := flight_controller.latest("ATTITUDE", MAX_AGE_S)) is None:
        return None
    message, age = latest
    return Attitude(
        age_s=round(age, 1),
        roll_deg=_number(math.degrees(message.roll)),
        pitch_deg=_number(math.degrees(message.pitch)),
        yaw_deg=_number(math.degrees(message.yaw) % 360),
    )


def _motion() -> Motion | None:
    if (latest := flight_controller.latest("VFR_HUD", MAX_AGE_S)) is None:
        return None
    message, age = latest
    return Motion(
        age_s=round(age, 1),
        ground_speed_m_s=_number(message.groundspeed),
        air_speed_m_s=_number(message.airspeed),
        climb_rate_m_s=_number(message.climb),
        altitude_msl_m=_number(message.alt),
    )


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
def get_telemetry() -> Telemetry:
    """Get the drone's current status, battery, GPS, position, attitude and speed.

    A null value means the flight controller is not reporting it, not that it is zero.
    """
    try:
        heartbeat = flight_controller.wait_heartbeat(HEARTBEAT_WAIT_S)
    except ConnectionError as error:
        raise ToolError(f"No telemetry. {error}. Check that the flight controller is powered and connected.") from error

    return Telemetry(
        system_id=heartbeat.get_srcSystem(),
        vehicle_type=_enum_name("MAV_TYPE", heartbeat.type),
        autopilot=_enum_name("MAV_AUTOPILOT", heartbeat.autopilot),
        armed=bool(heartbeat.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED),
        flight_mode=mavutil.mode_string_v10(heartbeat),
        system_status=_enum_name("MAV_STATE", heartbeat.system_status),
        battery=_battery(),
        gps=_gps(),
        position=_position(),
        attitude=_attitude(),
        motion=_motion(),
    )
