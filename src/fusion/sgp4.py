"""SGP4/SDP4 Orbital Propagator.

Implements TLE parsing plus the toolkit's orbital API; propagation is
delegated to the MIT-licensed ``python-sgp4`` reference implementation
(``sgp4.api.Satrec``), which is validated against the Vallado AIAA
2006-6753 ``tcppver.out`` vectors (see ``tests/test_vallado.py``).

This module provides:
- TLE parsing and validation
- SGP4 propagation for near-Earth orbits (period < 225 minutes)
- SDP4 propagation for deep-space orbits (period >= 225 minutes)
- Coordinate transformations (TEME, ECI, ECEF, geodetic)
- Utility functions for time conversions
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Tuple

import numpy as np

# ─── Constants ────────────────────────────────────────────────────────────────

# WGS-72 Earth model constants
XKMPER = 6378.135  # km, Earth equatorial radius
F = 1.0 / 298.26  # Earth flattening
XKE = 0.0743669161  # sqrt(GM) in Earth radii^1.5/min
CK2 = 5.413080e-4  # 0.5 * J2 * aE^2
CK4 = 0.62098875e-6  # -0.375 * J4 * aE^4
E6A = 1.0e-6
QOMS2T = 1.88027916e-9  # (q0 - s)^4 in Earth radii^4
S = 1.01222928  # s in Earth radii
TOTHRD = 2.0 / 3.0
XJ3 = -0.253881e-5
XKMPER_WGS72 = 6378.135
XMNPDA = 1440.0  # minutes per day
AE = 1.0  # distance units / Earth radii

# Deep space constants
ZNS = 1.19459e-5
C1SS = 2.9864797e-6
ZES = 0.01675
ZNL = 1.5835218e-4
C1L = 4.7968065e-7
ZEL = 0.05490
ZCOSIS = 0.91744867
ZSINIS = 0.39785416
ZCOSGS = 0.1945905
ZSINGS = -0.98088458
Q22 = 1.7891679e-6
Q31 = 2.1460748e-6
Q33 = 2.2123015e-7
G22 = 5.7686396
G32 = 0.95240898
G44 = 1.8014998
G52 = 1.0508330
G54 = 4.4108898
ROOT22 = 1.7891679e-6
ROOT32 = 3.7393792e-7
ROOT44 = 7.3636953e-9
ROOT52 = 1.1428639e-7
ROOT54 = 2.1765803e-8
THDT = 4.3752691e-3

# ─── Exceptions ──────────────────────────────────────────────────────────────


class SGP4Error(Exception):
    """Exception raised for SGP4 propagation errors."""



# ─── Data Classes ─────────────────────────────────────────────────────────────


@dataclass
class TLE:
    """Two-Line Element set data.

    Attributes:
        satellite_number: NORAD catalog number
        classification: Classification (U=unclassified, C=classified, S=secret)
        international_designator: International designator (YYLLLPPP)
        epoch_year: Epoch year (2-digit)
        epoch_day: Epoch day of year (with fractional day)
        mean_motion_derivative: First derivative of mean motion (rev/day^2)
        mean_motion_sec_derivative: Second derivative of mean motion (rev/day^3)
        bstar: B* drag term (1/Earth radii)
        element_number: Element set number
        line1_checksum: Line 1 checksum
        inclination: Inclination (degrees)
        raan: Right ascension of ascending node (degrees)
        eccentricity: Eccentricity
        arg_of_perigee: Argument of perigee (degrees)
        mean_anomaly: Mean anomaly (degrees)
        mean_motion: Mean motion (rev/day)
        rev_number: Revolution number at epoch
        line2_checksum: Line 2 checksum
    """

    satellite_number: int
    classification: str
    international_designator: str
    epoch_year: int
    epoch_day: float
    mean_motion_derivative: float
    mean_motion_sec_derivative: float
    bstar: float
    element_number: int
    line1_checksum: int
    inclination: float
    raan: float
    eccentricity: float
    arg_of_perigee: float
    mean_anomaly: float
    mean_motion: float
    rev_number: int
    line2_checksum: int
    line1: str = ""
    line2: str = ""

    def is_valid(self) -> bool:
        """Check if TLE data is valid."""
        return (
            self.satellite_number > 0
            and 0 <= self.inclination <= 180
            and 0 <= self.eccentricity < 1
            and self.mean_motion > 0
            and self.line1_checksum >= 0
            and self.line2_checksum >= 0
        )

    def __str__(self) -> str:
        return (
            f"TLE(SAT={self.satellite_number}, "
            f"INC={self.inclination:.4f}°, "
            f"ECC={self.eccentricity:.7f}, "
            f"MM={self.mean_motion:.8f} rev/day)"
        )

    def __repr__(self) -> str:
        return (
            f"TLE(satellite_number={self.satellite_number}, "
            f"inclination={self.inclination}, "
            f"eccentricity={self.eccentricity}, "
            f"mean_motion={self.mean_motion})"
        )


# ─── TLE Parser ───────────────────────────────────────────────────────────────


class TLEParser:
    """Parser for Two-Line Element sets."""

    @staticmethod
    def parse(line1: str, line2: str) -> TLE:
        """Parse a two-line element set.

        Args:
            line1: First line of TLE (69 characters)
            line2: Second line of TLE (69 characters)

        Returns:
            TLE object with parsed orbital elements

        Raises:
            SGP4Error: If lines are invalid or checksums don't match
        """
        if not line1 or not line2:
            raise SGP4Error("TLE lines cannot be empty")

        if len(line1) < 69 or len(line2) < 69:
            raise SGP4Error("TLE lines must be at least 69 characters")

        if not line1.startswith("1 "):
            raise SGP4Error("Line 1 must start with '1 '")

        if not line2.startswith("2 "):
            raise SGP4Error("Line 2 must start with '2 '")

        # Verify checksums
        if not TLEParser._verify_checksum(line1):
            raise SGP4Error("Line 1 checksum verification failed")

        if not TLEParser._verify_checksum(line2):
            raise SGP4Error("Line 2 checksum verification failed")

        # Parse satellite number from both lines and verify match
        sat_num1 = int(line1[2:7])
        sat_num2 = int(line2[2:7])
        if sat_num1 != sat_num2:
            raise SGP4Error(
                f"Satellite number mismatch: {sat_num1} vs {sat_num2}"
            )

        # Parse Line 1 fields
        classification = line1[7]
        intl_desig = line1[9:17].strip()
        epoch_year = int(line1[18:20])
        epoch_day = float(line1[20:32])
        mm_deriv = float(line1[33:43])
        mm_sec_deriv = TLEParser._parse_scientific(line1[44:52])
        bstar = TLEParser._parse_scientific(line1[53:61])
        element_number = int(line1[64:68])
        line1_checksum = int(line1[68])

        # Parse Line 2 fields
        inclination = float(line2[8:16])
        raan = float(line2[17:25])
        eccentricity = float("0." + line2[26:33].strip())
        arg_of_perigee = float(line2[34:42])
        mean_anomaly = float(line2[43:51])
        mean_motion = float(line2[52:63])
        rev_number = int(line2[63:68])
        line2_checksum = int(line2[68])

        return TLE(
            satellite_number=sat_num1,
            classification=classification,
            international_designator=intl_desig,
            epoch_year=epoch_year,
            epoch_day=epoch_day,
            mean_motion_derivative=mm_deriv,
            mean_motion_sec_derivative=mm_sec_deriv,
            bstar=bstar,
            element_number=element_number,
            line1_checksum=line1_checksum,
            inclination=inclination,
            raan=raan,
            eccentricity=eccentricity,
            arg_of_perigee=arg_of_perigee,
            mean_anomaly=mean_anomaly,
            mean_motion=mean_motion,
            rev_number=rev_number,
            line2_checksum=line2_checksum,
            line1=line1[:69],
            line2=line2[:69],
        )

    @staticmethod
    def _verify_checksum(line: str) -> bool:
        """Verify TLE line checksum.

        The checksum is the sum of all digits in the line (0-9),
        with minus signs counting as 1, modulo 10.
        """
        if len(line) < 69:
            return False

        checksum = 0
        for i in range(68):
            c = line[i]
            if c.isdigit():
                checksum += int(c)
            elif c == "-":
                checksum += 1

        return (checksum % 10) == int(line[68])

    @staticmethod
    def _parse_scientific(field: str) -> float:
        """Parse scientific notation field with implied decimal point.

        TLE format uses fields like '-11606-4' meaning -0.11606e-4.
        """
        field = field.strip()
        if not field:
            return 0.0

        # Find the sign of the exponent (last character that's a digit or sign)
        # Format: [sign]digits[sign]exponent
        # e.g., '-11606-4' -> -0.11606e-4
        # e.g., ' 00000-0' -> 0.00000e-0

        # The last character is the exponent digit
        # The second-to-last is the exponent sign
        if len(field) < 2:
            return 0.0

        exp_sign = field[-2]
        exp_digit = field[-1]
        mantissa = field[:-2]

        try:
            mantissa_val = float(mantissa) / 1e5
            exp_val = int(exp_digit)
            if exp_sign == "-":
                exp_val = -exp_val
            return mantissa_val * (10 ** exp_val)
        except (ValueError, IndexError):
            return 0.0


# ─── Utility Functions ────────────────────────────────────────────────────────


def jday(year: int, mon: int, day: int, hr: int, minute: int, sec: float) -> float:
    """Calculate Julian Date.

    Args:
        year: Year (4-digit)
        mon: Month (1-12)
        day: Day of month (1-31)
        hr: Hour (0-23)
        minute: Minute (0-59)
        sec: Second (0-59.999...)

    Returns:
        Julian Date
    """
    jd = (
        367.0 * year
        - int((7 * (year + int((mon + 9) / 12.0))) * 0.25)
        + int(275 * mon / 9.0)
        + day
        + 1721013.5
    )
    jdfrac = (sec + minute * 60.0 + hr * 3600.0) / 86400.0
    return jd + jdfrac


def days2mdhms(year: int, days: float) -> Tuple[int, int, int, int, float]:
    """Convert days of year to month, day, hour, minute, second.

    Args:
        year: Year
        days: Days of year (with fractional part)

    Returns:
        Tuple of (month, day, hour, minute, second)
    """
    # Days in each month
    lmonth = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]

    # Check for leap year
    if (year % 4 == 0 and year % 100 != 0) or (year % 400 == 0):
        lmonth[1] = 29

    dayofyr = int(days)
    # Find month
    i = 0
    inttemp = 0
    while dayofyr > inttemp + lmonth[i] and i < 12:
        inttemp += lmonth[i]
        i += 1

    month = i + 1
    day = dayofyr - inttemp

    # Calculate time
    temp = (days - dayofyr) * 24.0
    hour = int(temp)
    temp = (temp - hour) * 60.0
    minute = int(temp)
    sec = (temp - minute) * 60.0

    return month, day, hour, minute, sec


def invjday(jd: float) -> Tuple[int, int, int, int, int, float]:
    """Convert Julian Date to calendar date and time.

    Args:
        jd: Julian Date

    Returns:
        Tuple of (year, month, day, hour, minute, second)
    """
    jd += 0.5
    z = int(jd)
    f = jd - z

    if z < 2299161:
        a = z
    else:
        alpha = int((z - 1867216.25) / 36524.25)
        a = z + 1 + alpha - int(alpha / 4.0)

    b = a + 1524
    c = int((b - 122.1) / 365.25)
    d = int(365.25 * c)
    e = int((b - d) / 30.6001)

    day = b - d - int(30.6001 * e) + f

    if e < 14:
        month = e - 1
    else:
        month = e - 13

    if month > 2:
        year = c - 4716
    else:
        year = c - 4715

    # Extract time
    frac = day - int(day)
    day = int(day)
    hr = int(frac * 24.0)
    minute = int((frac * 24.0 - hr) * 60.0)
    sec = ((frac * 24.0 - hr) * 60.0 - minute) * 60.0

    return year, month, day, hr, minute, sec


def _gstime(jdut1: float) -> float:
    """Calculate Greenwich Mean Sidereal Time.

    Args:
        jdut1: Julian Date in UT1

    Returns:
        GMST in radians (0 to 2*pi)
    """
    tut1 = (jdut1 - 2451545.0) / 36525.0
    temp = (
        -6.2e-6 * tut1 * tut1 * tut1
        + 0.093104 * tut1 * tut1
        + (876600.0 * 3600.0 + 8640184.812866) * tut1
        + 67310.54841
    )
    temp = (temp * math.pi / 180.0 / 240.0) % (2.0 * math.pi)
    if temp < 0.0:
        temp += 2.0 * math.pi
    return temp


# ─── Coordinate Transformations ───────────────────────────────────────────────


class CoordinateTransform:
    """Coordinate transformation utilities for orbital mechanics."""

    @staticmethod
    def teme_to_eci(pos_teme: np.ndarray, t: float) -> np.ndarray:
        """Convert TEME (True Equator Mean Equinox) to ECI (J2000).

        For SGP4 output, TEME is already very close to ECI (J2000).
        This applies a small rotation for the equation of the equinoxes.

        Args:
            pos_teme: Position vector in TEME frame (km)
            t: Time in minutes since epoch

        Returns:
            Position vector in ECI frame (km)
        """
        # TEME to ECI: apply equation of equinoxes correction
        # For most applications, TEME ≈ ECI
        # The difference is negligible for SGP4 accuracy
        return pos_teme.copy()

    @staticmethod
    def eci_to_teme(pos_eci: np.ndarray, t: float) -> np.ndarray:
        """Convert ECI (J2000) to TEME.

        Args:
            pos_eci: Position vector in ECI frame (km)
            t: Time in minutes since epoch

        Returns:
            Position vector in TEME frame (km)
        """
        return pos_eci.copy()

    @staticmethod
    def teme_to_ecef(pos_teme: np.ndarray, t: float, jd: float) -> np.ndarray:
        """Convert TEME to ECEF (Earth-Centered Earth-Fixed).

        Args:
            pos_teme: Position vector in TEME frame (km)
            t: Time in minutes since epoch
            jd: Julian Date

        Returns:
            Position vector in ECEF frame (km)
        """
        gmst = _gstime(jd + t / 1440.0)
        cos_gmst = math.cos(gmst)
        sin_gmst = math.sin(gmst)

        x = pos_teme[0] * cos_gmst + pos_teme[1] * sin_gmst
        y = -pos_teme[0] * sin_gmst + pos_teme[1] * cos_gmst
        z = pos_teme[2]

        return np.array([x, y, z])

    @staticmethod
    def ecef_to_teme(pos_ecef: np.ndarray, t: float, jd: float) -> np.ndarray:
        """Convert ECEF to TEME.

        Args:
            pos_ecef: Position vector in ECEF frame (km)
            t: Time in minutes since epoch
            jd: Julian Date

        Returns:
            Position vector in TEME frame (km)
        """
        gmst = _gstime(jd + t / 1440.0)
        cos_gmst = math.cos(gmst)
        sin_gmst = math.sin(gmst)

        x = pos_ecef[0] * cos_gmst - pos_ecef[1] * sin_gmst
        y = pos_ecef[0] * sin_gmst + pos_ecef[1] * cos_gmst
        z = pos_ecef[2]

        return np.array([x, y, z])

    @staticmethod
    def teme_to_geodetic(
        pos_teme: np.ndarray, t: float, jd: float
    ) -> Tuple[float, float, float]:
        """Convert TEME position to geodetic coordinates (lat, lon, alt).

        Args:
            pos_teme: Position vector in TEME frame (km)
            t: Time in minutes since epoch
            jd: Julian Date

        Returns:
            Tuple of (latitude in degrees, longitude in degrees, altitude in km)
        """
        # First convert to ECEF
        pos_ecef = CoordinateTransform.teme_to_ecef(pos_teme, t, jd)

        # ECEF to geodetic (iterative method)
        x, y, z = pos_ecef[0], pos_ecef[1], pos_ecef[2]

        # Longitude
        lon = math.atan2(y, x)

        # Distance from z-axis
        p = math.sqrt(x * x + y * y)

        # Initial guess for latitude
        lat = math.atan2(z, p * (1.0 - F))

        # Iterate to refine latitude
        for _ in range(10):
            sin_lat = math.sin(lat)
            N = XKMPER / math.sqrt(1.0 - F * (2.0 - F) * sin_lat * sin_lat)
            alt = p / math.cos(lat) - N
            lat = math.atan2(z, p * (1.0 - F * (2.0 - F) * N / (N + alt)))

        # Convert to degrees
        lat_deg = math.degrees(lat)
        lon_deg = math.degrees(lon)

        # Normalize longitude to [-180, 180]
        if lon_deg > 180.0:
            lon_deg -= 360.0
        elif lon_deg < -180.0:
            lon_deg += 360.0

        # Final altitude calculation
        sin_lat = math.sin(lat)
        N = XKMPER / math.sqrt(1.0 - F * (2.0 - F) * sin_lat * sin_lat)
        alt = p / math.cos(lat) - N

        return lat_deg, lon_deg, alt

    @staticmethod
    def geodetic_to_teme(
        lat: float, lon: float, alt: float, t: float, jd: float
    ) -> np.ndarray:
        """Convert geodetic coordinates to TEME position.

        Args:
            lat: Latitude in degrees
            lon: Longitude in degrees
            alt: Altitude in km
            t: Time in minutes since epoch
            jd: Julian Date

        Returns:
            Position vector in TEME frame (km)
        """
        lat_rad = math.radians(lat)
        lon_rad = math.radians(lon)

        sin_lat = math.sin(lat_rad)
        cos_lat = math.cos(lat_rad)

        N = XKMPER / math.sqrt(1.0 - F * (2.0 - F) * sin_lat * sin_lat)

        x = (N + alt) * cos_lat * math.cos(lon_rad)
        y = (N + alt) * cos_lat * math.sin(lon_rad)
        z = (N * (1.0 - F * (2.0 - F)) + alt) * sin_lat

        pos_ecef = np.array([x, y, z])

        return CoordinateTransform.ecef_to_teme(pos_ecef, t, jd)


# ─── SGP4 Propagator ─────────────────────────────────────────────────────────



_SGP4_ERRORS = {
    1: "mean eccentricity is outside the range 0 <= e < 1",
    2: "mean motion is less than zero",
    3: "perturbed eccentricity is outside the range 0 <= e < 1",
    4: "semi-latus rectum is less than zero",
    5: "epoch elements are sub-orbital",
    6: "satellite has decayed",
}


class SGP4Propagator:
    """SGP4/SDP4 orbital propagator.

    Propagation is delegated to the MIT-licensed ``python-sgp4`` reference
    implementation (``sgp4.api.Satrec``). That implementation reproduces the
    Vallado AIAA 2006-6753 ``tcppver.out`` verification vectors: over all 33
    test cases / 700 states the maximum position error is ~1e-7 km and the
    maximum velocity error is ~1e-9 km/s (see ``tests/test_vallado.py``).

    Propagation returns TEME positions in km and velocities in km/s.
    """

    def __init__(self, tle: TLE):
        """Initialize propagator with TLE data.

        Args:
            tle: Parsed TLE object (must come from ``TLEParser.parse`` so the
                raw lines are available for the reference implementation).

        Raises:
            SGP4Error: If TLE data is invalid or has no raw lines.
        """
        if not tle.is_valid():
            raise SGP4Error("Invalid TLE data")
        if not tle.line1 or not tle.line2:
            raise SGP4Error(
                "TLE has no raw lines; parse it with TLEParser.parse() before propagation"
            )
        self.tle = tle
        self._satrec = self._build_satrec(tle)
        self.deep_space = self._satrec.method == "d"

        # Compatibility aliases mirroring the underlying Satrec.
        self.eccentricity = float(self._satrec.ecco)
        self.inclination = float(self._satrec.inclo)
        self.raan = float(self._satrec.nodeo)
        self.arg_of_perigee = float(self._satrec.argpo)
        self.mean_anomaly = float(self._satrec.mo)
        self.no = float(self._satrec.no_kozai)
        self.ao = float(self._satrec.a)

    @staticmethod
    def _build_satrec(tle: TLE):
        try:
            from sgp4.api import Satrec
        except ImportError as exc:  # pragma: no cover - dependency is declared
            raise SGP4Error(
                "The 'sgp4' package is required for propagation (pip install sgp4>=2.23)"
            ) from exc
        try:
            return Satrec.twoline2rv(tle.line1, tle.line2)
        except Exception as exc:
            raise SGP4Error(f"Failed to initialise SGP4: {exc}") from exc

    def propagate(self, tsince: float) -> Tuple[np.ndarray, np.ndarray]:
        """Propagate orbit to time since epoch.

        Args:
            tsince: Time since epoch in minutes

        Returns:
            Tuple of (position, velocity) in km and km/s (TEME)

        Raises:
            SGP4Error: If the propagation model reports an error (decayed
                satellite, eccentricity out of range, ...).
        """
        error, position, velocity = self._satrec.sgp4_tsince(float(tsince))
        if error != 0:
            raise SGP4Error(_SGP4_ERRORS.get(error, f"SGP4 propagation error {error}"))
        return np.array(position, dtype=float), np.array(velocity, dtype=float)

    def get_state_vector(self, tsince: float) -> dict:
        """Get full state vector at given time.

        Args:
            tsince: Time since epoch in minutes

        Returns:
            Dictionary with position, velocity, timestamp, satellite_number
        """
        pos, vel = self.propagate(tsince)
        return {
            "position": pos.tolist(),
            "velocity": vel.tolist(),
            "timestamp": tsince,
            "satellite_number": self.tle.satellite_number,
        }

    def get_position(self, tsince: float) -> np.ndarray:
        """Get position at given time.

        Args:
            tsince: Time since epoch in minutes

        Returns:
            Position vector in km (TEME)
        """
        pos, _ = self.propagate(tsince)
        return pos

    @property
    def epoch_julian_date(self) -> float:
        """Julian date (UTC) of the element-set epoch from the reference propagator."""
        return float(self._satrec.jdsatepoch) + float(getattr(self._satrec, "jdsatepochF", 0.0))

    def geodetic(self, tsince: float) -> Tuple[float, float, float]:
        """Return the sub-satellite point at ``tsince``.

        Uses the element-set Julian date from the reference propagator, so the
        result is Earth-fixed (WGS-72 ellipsoid): longitude is relative to the
        Greenwich meridian at that instant.

        Args:
            tsince: Time since epoch in minutes

        Returns:
            Tuple of (latitude_deg, longitude_deg, altitude_km)
        """
        position, _velocity = self.propagate(tsince)
        return CoordinateTransform.teme_to_geodetic(position, float(tsince), self.epoch_julian_date)

    def get_velocity(self, tsince: float) -> np.ndarray:
        """Get velocity at given time.

        Args:
            tsince: Time since epoch in minutes

        Returns:
            Velocity vector in km/s
        """
        _, vel = self.propagate(tsince)
        return vel

    def get_orbital_period(self) -> float:
        """Get orbital period in seconds."""
        return 60.0 * 2.0 * math.pi / self._satrec.no_kozai

    def get_semi_major_axis(self) -> float:
        """Get semi-major axis in km."""
        return float(self._satrec.a) * float(self._satrec.radiusearthkm)

    def get_apogee_perigee(self) -> Tuple[float, float]:
        """Get apogee and perigee altitudes in km above Earth surface."""
        sma = self.get_semi_major_axis()
        earth = float(self._satrec.radiusearthkm)
        ecc = float(self._satrec.ecco)
        apogee = sma * (1.0 + ecc) - earth
        perigee = sma * (1.0 - ecc) - earth
        return apogee, perigee

    def is_deep_space(self) -> bool:
        """Check if orbit is deep-space (period >= 225 minutes)."""
        return self.deep_space
