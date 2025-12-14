"""Robot detection using YOLO and color-based methods"""

import cv2
import numpy as np
from dataclasses import dataclass
from typing import Any


@dataclass
class Detection:
    """A detected object in a frame"""
    bbox: tuple[int, int, int, int]  # x, y, width, height
    confidence: float
    class_name: str
    alliance: str | None = None  # "red", "blue", or None
    team_number: int | None = None
    center: tuple[int, int] | None = None

    def __post_init__(self):
        if self.center is None:
            x, y, w, h = self.bbox
            self.center = (x + w // 2, y + h // 2)


class RobotDetector:
    """
    Detects FRC robots in video frames.

    Uses a combination of:
    1. YOLO object detection for robot-like objects
    2. Color detection for alliance identification (red vs blue bumpers)
    3. OCR for team number identification (when visible)
    """

    # HSV color ranges for alliance detection
    RED_LOWER_1 = np.array([0, 100, 100])
    RED_UPPER_1 = np.array([10, 255, 255])
    RED_LOWER_2 = np.array([160, 100, 100])
    RED_UPPER_2 = np.array([180, 255, 255])

    BLUE_LOWER = np.array([100, 100, 100])
    BLUE_UPPER = np.array([130, 255, 255])

    def __init__(self, model_path: str | None = None, use_gpu: bool = True):
        """
        Initialize the robot detector.

        Args:
            model_path: Path to custom YOLO model. If None, uses YOLOv8n.
            use_gpu: Whether to use GPU acceleration if available.
        """
        self.model = None
        self.model_path = model_path
        self.use_gpu = use_gpu
        self._load_model()

    def _load_model(self):
        """Load the YOLO model"""
        try:
            from ultralytics import YOLO

            if self.model_path:
                self.model = YOLO(self.model_path)
            else:
                # Use pretrained YOLOv8 for general object detection
                # Can be fine-tuned on FRC robot images
                self.model = YOLO("yolov8n.pt")

            if self.use_gpu:
                # Let ultralytics handle device selection
                pass
        except ImportError:
            print("Warning: ultralytics not installed. Using fallback detection.")
            self.model = None

    def detect_robots(
        self,
        frame: np.ndarray,
        confidence_threshold: float = 0.3
    ) -> list[Detection]:
        """
        Detect robots in a frame.

        Args:
            frame: BGR image as numpy array
            confidence_threshold: Minimum confidence for detections

        Returns:
            List of Detection objects
        """
        detections = []

        if self.model is not None:
            # Use YOLO for detection
            results = self.model(frame, verbose=False)

            for result in results:
                boxes = result.boxes
                if boxes is None:
                    continue

                for box in boxes:
                    # Get bounding box
                    x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()
                    conf = float(box.conf[0])
                    cls = int(box.cls[0])
                    class_name = result.names[cls]

                    if conf < confidence_threshold:
                        continue

                    # Filter for objects that could be robots
                    # In a custom model, this would be the "robot" class
                    # For general YOLO, we look for larger objects
                    robot_classes = ["car", "truck", "bus", "train"]  # Approximations
                    if class_name not in robot_classes and self.model_path is None:
                        continue

                    bbox = (int(x1), int(y1), int(x2 - x1), int(y2 - y1))

                    # Determine alliance color from bumpers
                    alliance = self._detect_alliance_color(frame, bbox)

                    detections.append(Detection(
                        bbox=bbox,
                        confidence=conf,
                        class_name="robot",
                        alliance=alliance
                    ))
        else:
            # Fallback: Use color-based detection
            detections = self._color_based_detection(frame)

        return detections

    def _detect_alliance_color(
        self,
        frame: np.ndarray,
        bbox: tuple[int, int, int, int]
    ) -> str | None:
        """Detect alliance color (red/blue) from bumper colors"""
        x, y, w, h = bbox

        # Focus on the lower portion where bumpers typically are
        bumper_region = frame[y + h//2:y + h, x:x + w]

        if bumper_region.size == 0:
            return None

        # Convert to HSV
        hsv = cv2.cvtColor(bumper_region, cv2.COLOR_BGR2HSV)

        # Detect red
        mask_red1 = cv2.inRange(hsv, self.RED_LOWER_1, self.RED_UPPER_1)
        mask_red2 = cv2.inRange(hsv, self.RED_LOWER_2, self.RED_UPPER_2)
        red_pixels = cv2.countNonZero(mask_red1) + cv2.countNonZero(mask_red2)

        # Detect blue
        mask_blue = cv2.inRange(hsv, self.BLUE_LOWER, self.BLUE_UPPER)
        blue_pixels = cv2.countNonZero(mask_blue)

        # Determine alliance based on dominant color
        total_pixels = bumper_region.shape[0] * bumper_region.shape[1]
        min_ratio = 0.05  # At least 5% of bumper region should be alliance color

        if red_pixels > blue_pixels and red_pixels / total_pixels > min_ratio:
            return "red"
        elif blue_pixels > red_pixels and blue_pixels / total_pixels > min_ratio:
            return "blue"

        return None

    def _color_based_detection(self, frame: np.ndarray) -> list[Detection]:
        """
        Fallback detection using color segmentation.

        Looks for clusters of red or blue (bumper colors).
        """
        detections = []
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

        for alliance, masks in [
            ("red", [
                cv2.inRange(hsv, self.RED_LOWER_1, self.RED_UPPER_1),
                cv2.inRange(hsv, self.RED_LOWER_2, self.RED_UPPER_2)
            ]),
            ("blue", [cv2.inRange(hsv, self.BLUE_LOWER, self.BLUE_UPPER)])
        ]:
            # Combine masks
            if len(masks) > 1:
                mask = masks[0] | masks[1]
            else:
                mask = masks[0]

            # Clean up mask
            kernel = np.ones((5, 5), np.uint8)
            mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)

            # Find contours
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

            for contour in contours:
                area = cv2.contourArea(contour)

                # Filter by size (robots are reasonably large in frame)
                if area < 1000:  # Minimum area threshold
                    continue

                x, y, w, h = cv2.boundingRect(contour)

                # Expand bounding box to include full robot
                expansion = 2.0
                new_h = int(h * expansion)
                new_y = max(0, y - (new_h - h))

                detections.append(Detection(
                    bbox=(x, new_y, w, new_h),
                    confidence=0.5,  # Lower confidence for color-based detection
                    class_name="robot",
                    alliance=alliance
                ))

        return detections

    def detect_game_pieces(
        self,
        frame: np.ndarray,
        game_year: int
    ) -> list[Detection]:
        """
        Detect game pieces in a frame.

        Args:
            frame: BGR image
            game_year: Game year (2024 or 2025) for piece-specific detection

        Returns:
            List of game piece detections
        """
        detections = []
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

        if game_year == 2024:
            # Crescendo: Orange notes
            orange_lower = np.array([10, 100, 100])
            orange_upper = np.array([25, 255, 255])
            mask = cv2.inRange(hsv, orange_lower, orange_upper)
            piece_name = "note"

        elif game_year == 2025:
            # Reefscape: White coral and green algae
            # Detect both
            white_lower = np.array([0, 0, 200])
            white_upper = np.array([180, 30, 255])

            green_lower = np.array([35, 100, 100])
            green_upper = np.array([85, 255, 255])

            mask_white = cv2.inRange(hsv, white_lower, white_upper)
            mask_green = cv2.inRange(hsv, green_lower, green_upper)

            # Process each separately
            for mask, piece_name in [(mask_white, "coral"), (mask_green, "algae")]:
                piece_detections = self._detect_from_mask(mask, piece_name)
                detections.extend(piece_detections)

            return detections
        else:
            return []

        detections = self._detect_from_mask(mask, piece_name)
        return detections

    def _detect_from_mask(self, mask: np.ndarray, class_name: str) -> list[Detection]:
        """Helper to detect objects from a color mask"""
        detections = []

        # Clean up mask
        kernel = np.ones((3, 3), np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        for contour in contours:
            area = cv2.contourArea(contour)
            if area < 100:  # Minimum size
                continue

            x, y, w, h = cv2.boundingRect(contour)

            detections.append(Detection(
                bbox=(x, y, w, h),
                confidence=0.6,
                class_name=class_name
            ))

        return detections

    def assign_team_numbers(
        self,
        detections: list[Detection],
        red_teams: list[int],
        blue_teams: list[int],
        previous_assignments: dict[int, tuple[int, int]] | None = None
    ) -> list[Detection]:
        """
        Assign team numbers to detected robots based on position tracking.

        This is a heuristic approach that works best when robots don't
        cross paths frequently. For more accurate tracking, use the
        RobotTracker class.

        Args:
            detections: List of robot detections
            red_teams: List of red alliance team numbers
            blue_teams: List of blue alliance team numbers
            previous_assignments: Dict mapping team_number to (x, y) position

        Returns:
            Detections with team_number assigned
        """
        # Separate by alliance
        red_detections = [d for d in detections if d.alliance == "red"]
        blue_detections = [d for d in detections if d.alliance == "blue"]

        if previous_assignments is None:
            # Initial assignment based on position (left to right)
            red_detections.sort(key=lambda d: d.center[0])
            blue_detections.sort(key=lambda d: d.center[0])

            for i, det in enumerate(red_detections[:3]):
                det.team_number = red_teams[i] if i < len(red_teams) else None

            for i, det in enumerate(blue_detections[:3]):
                det.team_number = blue_teams[i] if i < len(blue_teams) else None
        else:
            # Assignment based on proximity to previous positions
            for alliance_detections, teams in [
                (red_detections, red_teams),
                (blue_detections, blue_teams)
            ]:
                available_teams = set(teams)

                for det in alliance_detections:
                    if not available_teams:
                        break

                    # Find closest team
                    best_team = None
                    best_dist = float('inf')

                    for team in available_teams:
                        if team in previous_assignments:
                            prev_pos = previous_assignments[team]
                            dist = np.sqrt(
                                (det.center[0] - prev_pos[0])**2 +
                                (det.center[1] - prev_pos[1])**2
                            )
                            if dist < best_dist:
                                best_dist = dist
                                best_team = team

                    if best_team is not None:
                        det.team_number = best_team
                        available_teams.remove(best_team)

        return detections
