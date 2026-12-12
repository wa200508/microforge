# Geocentric Cartesian coordinate frames

Earth-centered, Earth-fixed (ECEF) coordinates use a Cartesian origin at
Earth's center. The positive Z axis points toward the North Pole. The positive
X axis passes through zero latitude and zero longitude, and positive Y passes
through zero latitude and east longitude 90°. Both spherical and ellipsoidal
Earth models can use an Earth-fixed frame. The surface model determines how
geodetic latitude maps to the axes.

Earth-centered inertial (ECI) coordinates have a geocentric origin and axes
fixed relative to an inertial reference, so a transform from an Earth-fixed
location typically depends on time. Local east, north, up (ENU) coordinates
use a tangent-plane origin at a selected observer location.

To identify a frame from an angle-to-Cartesian routine, evaluate the axes at
the equator, prime meridian, longitude 90° east, and poles. Inspect any time
or observer inputs. After conversion, a Euclidean norm of the difference
between two positions measures a chord. A surface geodesic follows the
specified surface.
