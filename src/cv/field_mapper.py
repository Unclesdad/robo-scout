"""Field coordinate mapping using homography"""

import cv2
import numpy as np
from dataclasses import dataclass


@dataclass
class FieldCoordinates:
    """Coordinates on the FRC field in meters"""
    x: float  # 0 = blue alliance wall
    y: float  # 0 = bottom of field (audience side)

    def to_tuple(self) -> tuple[float, float]:
        return (self.x, self.y)


class FieldMapper:
    """
    Maps pixel coordinates to field coordinates using homography.

    FRC field coordinate system:
    - Origin (0, 0) at blue alliance corner near audience
    - X axis runs along the field length (blue to red)
    - Y axis runs along the field width
    """

    def __init__(
        self,
        field_width: float = 16.54,  # meters (2024 field)
        field_height: float = 8.21,
    ):
        """
        Initialize the field mapper.

        Args:
            field_width: Field width in meters
            field_height: Field height in meters
        """
        self.field_width = field_width
        self.field_height = field_height

        # Homography matrix (pixel to field)
        self.H: np.ndarray | None = None

        # Inverse homography (field to pixel)
        self.H_inv: np.ndarray | None = None

        # Source (pixel) and destination (field) points for calibration
        self.pixel_points: np.ndarray | None = None
        self.field_points: np.ndarray | None = None

    def calibrate_from_corners(
        self,
        pixel_corners: list[tuple[int, int]],
        field_corners: list[tuple[float, float]] | None = None
    ):
        """
        Calibrate homography from field corner points.

        Args:
            pixel_corners: Four corners in pixel coordinates [TL, TR, BR, BL]
            field_corners: Four corners in field coordinates.
                          If None, assumes full field corners.
        """
        if len(pixel_corners) != 4:
            raise ValueError("Exactly 4 corner points required")

        self.pixel_points = np.array(pixel_corners, dtype=np.float32)

        if field_corners is None:
            # Default: corners of the full field
            self.field_points = np.array([
                [0, self.field_height],              # Top-left (blue side, top)
                [self.field_width, self.field_height],  # Top-right (red side, top)
                [self.field_width, 0],               # Bottom-right (red side, bottom)
                [0, 0],                              # Bottom-left (blue side, bottom)
            ], dtype=np.float32)
        else:
            self.field_points = np.array(field_corners, dtype=np.float32)

        # Calculate homography
        self.H, _ = cv2.findHomography(self.pixel_points, self.field_points)
        self.H_inv, _ = cv2.findHomography(self.field_points, self.pixel_points)

    def calibrate_from_reference_points(
        self,
        pixel_points: list[tuple[int, int]],
        field_points: list[tuple[float, float]]
    ):
        """
        Calibrate homography from multiple reference points.

        At least 4 non-collinear points are required.

        Args:
            pixel_points: Points in pixel coordinates
            field_points: Corresponding points in field coordinates (meters)
        """
        if len(pixel_points) < 4 or len(field_points) < 4:
            raise ValueError("At least 4 reference points required")

        self.pixel_points = np.array(pixel_points, dtype=np.float32)
        self.field_points = np.array(field_points, dtype=np.float32)

        self.H, _ = cv2.findHomography(self.pixel_points, self.field_points)
        self.H_inv, _ = cv2.findHomography(self.field_points, self.pixel_points)

    def pixel_to_field(self, x: int, y: int) -> FieldCoordinates | None:
        """
        Convert pixel coordinates to field coordinates.

        Args:
            x: Pixel x coordinate
            y: Pixel y coordinate

        Returns:
            Field coordinates in meters, or None if not calibrated
        """
        if self.H is None:
            return None

        point = np.array([[[x, y]]], dtype=np.float32)
        transformed = cv2.perspectiveTransform(point, self.H)

        return FieldCoordinates(
            x=float(transformed[0, 0, 0]),
            y=float(transformed[0, 0, 1])
        )

    def field_to_pixel(self, x: float, y: float) -> tuple[int, int] | None:
        """
        Convert field coordinates to pixel coordinates.

        Args:
            x: Field x coordinate in meters
            y: Field y coordinate in meters

        Returns:
            Pixel coordinates (x, y), or None if not calibrated
        """
        if self.H_inv is None:
            return None

        point = np.array([[[x, y]]], dtype=np.float32)
        transformed = cv2.perspectiveTransform(point, self.H_inv)

        return (int(transformed[0, 0, 0]), int(transformed[0, 0, 1]))

    def batch_pixel_to_field(
        self,
        points: list[tuple[int, int]]
    ) -> list[FieldCoordinates]:
        """Convert multiple pixel points to field coordinates"""
        if self.H is None:
            return []

        pts = np.array([[p] for p in points], dtype=np.float32)
        transformed = cv2.perspectiveTransform(pts, self.H)

        return [
            FieldCoordinates(x=float(t[0, 0]), y=float(t[0, 1]))
            for t in transformed
        ]

    def batch_field_to_pixel(
        self,
        points: list[tuple[float, float]]
    ) -> list[tuple[int, int]]:
        """Convert multiple field points to pixel coordinates"""
        if self.H_inv is None:
            return []

        pts = np.array([[p] for p in points], dtype=np.float32)
        transformed = cv2.perspectiveTransform(pts, self.H_inv)

        return [(int(t[0, 0]), int(t[0, 1])) for t in transformed]

    def draw_field_grid(
        self,
        frame: np.ndarray,
        grid_spacing: float = 1.0,  # meters
        color: tuple[int, int, int] = (0, 255, 0),
        thickness: int = 1
    ) -> np.ndarray:
        """
        Draw a grid overlay on the frame showing field coordinates.

        Args:
            frame: Image to draw on
            grid_spacing: Grid spacing in meters
            color: Line color (BGR)
            thickness: Line thickness

        Returns:
            Frame with grid overlay
        """
        if self.H_inv is None:
            return frame

        result = frame.copy()

        # Draw vertical lines (along X)
        x = 0
        while x <= self.field_width:
            p1 = self.field_to_pixel(x, 0)
            p2 = self.field_to_pixel(x, self.field_height)
            if p1 and p2:
                cv2.line(result, p1, p2, color, thickness)
            x += grid_spacing

        # Draw horizontal lines (along Y)
        y = 0
        while y <= self.field_height:
            p1 = self.field_to_pixel(0, y)
            p2 = self.field_to_pixel(self.field_width, y)
            if p1 and p2:
                cv2.line(result, p1, p2, color, thickness)
            y += grid_spacing

        return result

    def draw_field_zones(
        self,
        frame: np.ndarray,
        zones: list,  # List of FieldZone objects
        alpha: float = 0.3
    ) -> np.ndarray:
        """
        Draw field zones as colored overlays.

        Args:
            frame: Image to draw on
            zones: List of FieldZone objects
            alpha: Transparency (0-1)

        Returns:
            Frame with zone overlays
        """
        if self.H_inv is None:
            return frame

        overlay = frame.copy()
        result = frame.copy()

        alliance_colors = {
            "red": (0, 0, 255),
            "blue": (255, 0, 0),
            None: (128, 128, 128),
        }

        for zone in zones:
            # Get corner points in pixel coordinates
            corners_field = [
                (zone.x_min, zone.y_min),
                (zone.x_max, zone.y_min),
                (zone.x_max, zone.y_max),
                (zone.x_min, zone.y_max),
            ]
            corners_pixel = self.batch_field_to_pixel(corners_field)

            if len(corners_pixel) == 4:
                pts = np.array(corners_pixel, dtype=np.int32)
                color = alliance_colors.get(zone.alliance, (128, 128, 128))
                cv2.fillPoly(overlay, [pts], color)

        cv2.addWeighted(overlay, alpha, result, 1 - alpha, 0, result)
        return result

    def is_calibrated(self) -> bool:
        """Check if the mapper has been calibrated"""
        return self.H is not None

    def get_calibration_error(self) -> float:
        """
        Calculate the reprojection error of the calibration.

        Returns:
            Mean reprojection error in pixels
        """
        if not self.is_calibrated() or self.pixel_points is None:
            return float('inf')

        # Transform field points back to pixels and compare
        reprojected = cv2.perspectiveTransform(
            self.field_points.reshape(-1, 1, 2),
            self.H_inv
        ).reshape(-1, 2)

        errors = np.sqrt(np.sum((self.pixel_points - reprojected) ** 2, axis=1))
        return float(np.mean(errors))

    def estimate_corners_from_frame(self, frame: np.ndarray) -> list[tuple[int, int]] | None:
        """
        Attempt to automatically detect field corners in a frame.

        This uses edge detection and line fitting to find the field boundary.

        Args:
            frame: Video frame

        Returns:
            List of 4 corner points [TL, TR, BR, BL] or None if not detected
        """
        # Convert to grayscale
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        # Apply Gaussian blur
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)

        # Edge detection
        edges = cv2.Canny(blurred, 50, 150)

        # Dilate to connect edges
        kernel = np.ones((3, 3), np.uint8)
        dilated = cv2.dilate(edges, kernel, iterations=2)

        # Find contours
        contours, _ = cv2.findContours(dilated, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)

        # Find the largest quadrilateral
        best_contour = None
        max_area = 0
        frame_area = frame.shape[0] * frame.shape[1]

        for contour in contours:
            area = cv2.contourArea(contour)

            # Field should be a significant portion of the frame
            if area < frame_area * 0.1:
                continue

            # Approximate to polygon
            epsilon = 0.02 * cv2.arcLength(contour, True)
            approx = cv2.approxPolyDP(contour, epsilon, True)

            # Look for quadrilaterals
            if len(approx) == 4:
                if area > max_area:
                    max_area = area
                    best_contour = approx

        if best_contour is None:
            return None

        # Sort corners: TL, TR, BR, BL
        corners = best_contour.reshape(4, 2)
        return self._sort_corners(corners)

    def _sort_corners(self, corners: np.ndarray) -> list[tuple[int, int]]:
        """Sort corners in order: TL, TR, BR, BL"""
        sums = corners.sum(axis=1)
        diffs = np.diff(corners, axis=1).flatten()

        tl = corners[np.argmin(sums)]
        br = corners[np.argmax(sums)]
        tr = corners[np.argmin(diffs)]
        bl = corners[np.argmax(diffs)]

        return [
            (int(tl[0]), int(tl[1])),
            (int(tr[0]), int(tr[1])),
            (int(br[0]), int(br[1])),
            (int(bl[0]), int(bl[1])),
        ]
