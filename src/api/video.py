"""Video fetching and processing utilities"""

import os
import subprocess
import tempfile
from pathlib import Path
from dataclasses import dataclass
from typing import Generator
import cv2
import numpy as np


@dataclass
class VideoInfo:
    """Information about a video file"""
    path: str
    width: int
    height: int
    fps: float
    frame_count: int
    duration: float  # seconds

    @property
    def aspect_ratio(self) -> float:
        return self.width / self.height if self.height > 0 else 0


class VideoFetcher:
    """Fetches and processes match videos"""

    def __init__(self, cache_dir: str | None = None):
        """
        Initialize the video fetcher.

        Args:
            cache_dir: Directory to cache downloaded videos.
                      If None, uses a temp directory.
        """
        if cache_dir:
            self.cache_dir = Path(cache_dir)
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        else:
            self.cache_dir = Path(tempfile.gettempdir()) / "robo-scout-videos"
            self.cache_dir.mkdir(exist_ok=True)

    def download_youtube(self, video_id: str, output_path: str | None = None) -> str:
        """
        Download a YouTube video.

        Args:
            video_id: YouTube video ID
            output_path: Optional output path. If None, downloads to cache.

        Returns:
            Path to the downloaded video file.
        """
        if output_path is None:
            output_path = str(self.cache_dir / f"{video_id}.mp4")

        # Check if already cached
        if os.path.exists(output_path):
            return output_path

        url = f"https://www.youtube.com/watch?v={video_id}"

        # Use yt-dlp to download
        cmd = [
            "yt-dlp",
            "-f", "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best",
            "-o", output_path,
            "--merge-output-format", "mp4",
            url
        ]

        try:
            subprocess.run(cmd, check=True, capture_output=True, text=True)
        except subprocess.CalledProcessError as e:
            raise RuntimeError(f"Failed to download video: {e.stderr}")

        return output_path

    def get_video_info(self, video_path: str) -> VideoInfo:
        """Get information about a video file"""
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            raise RuntimeError(f"Failed to open video: {video_path}")

        try:
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            fps = cap.get(cv2.CAP_PROP_FPS)
            frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            duration = frame_count / fps if fps > 0 else 0

            return VideoInfo(
                path=video_path,
                width=width,
                height=height,
                fps=fps,
                frame_count=frame_count,
                duration=duration
            )
        finally:
            cap.release()

    def extract_frames(
        self,
        video_path: str,
        interval: float = 0.2,  # 1/5 second default
        start_time: float = 0,
        end_time: float | None = None
    ) -> Generator[tuple[float, np.ndarray], None, None]:
        """
        Extract frames from a video at regular intervals.

        Args:
            video_path: Path to the video file
            interval: Time between frames in seconds (default 0.2 = 5 fps)
            start_time: Start time in seconds
            end_time: End time in seconds (None = end of video)

        Yields:
            Tuples of (timestamp, frame) where frame is a numpy array (BGR)
        """
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            raise RuntimeError(f"Failed to open video: {video_path}")

        try:
            fps = cap.get(cv2.CAP_PROP_FPS)
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            duration = total_frames / fps if fps > 0 else 0

            if end_time is None:
                end_time = duration

            current_time = start_time

            while current_time < end_time:
                # Seek to the target frame
                frame_number = int(current_time * fps)
                cap.set(cv2.CAP_PROP_POS_FRAMES, frame_number)

                ret, frame = cap.read()
                if not ret:
                    break

                yield current_time, frame
                current_time += interval

        finally:
            cap.release()

    def extract_frame_at_time(self, video_path: str, timestamp: float) -> np.ndarray:
        """Extract a single frame at a specific timestamp"""
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            raise RuntimeError(f"Failed to open video: {video_path}")

        try:
            fps = cap.get(cv2.CAP_PROP_FPS)
            frame_number = int(timestamp * fps)
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_number)

            ret, frame = cap.read()
            if not ret:
                raise RuntimeError(f"Failed to read frame at timestamp {timestamp}")

            return frame
        finally:
            cap.release()

    def detect_match_boundaries(self, video_path: str) -> tuple[float, float]:
        """
        Detect the start and end of the actual match in a video.

        Many match videos include pre-match and post-match footage.
        This attempts to detect when the match actually starts and ends.

        Returns:
            Tuple of (start_time, end_time) in seconds
        """
        # This is a simplified implementation
        # A more sophisticated version would look for:
        # - Match start buzzer/horn sound
        # - Score overlay appearing
        # - Robot movement starting
        # - Timer appearing on screen

        info = self.get_video_info(video_path)

        # For now, use heuristics based on typical FRC video structure
        # Most match videos have ~10-30 seconds of pre-match
        # Match duration is 2:30 = 150 seconds

        # Default conservative estimates
        start_time = 15.0  # Skip first 15 seconds
        end_time = min(start_time + 160.0, info.duration)  # 150s match + buffer

        return start_time, end_time

    def detect_field_corners(self, frame: np.ndarray) -> list[tuple[int, int]] | None:
        """
        Detect the corners of the FRC field in a frame.

        This is used for homography calculation to map pixel coordinates
        to field coordinates.

        Returns:
            List of 4 corner points [(x, y), ...] or None if not detected
        """
        # Convert to grayscale
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        # Apply edge detection
        edges = cv2.Canny(gray, 50, 150)

        # Find contours
        contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)

        # Look for the largest quadrilateral (likely the field boundary)
        best_contour = None
        max_area = 0

        for contour in contours:
            # Approximate the contour
            epsilon = 0.02 * cv2.arcLength(contour, True)
            approx = cv2.approxPolyDP(contour, epsilon, True)

            # Check if it's a quadrilateral
            if len(approx) == 4:
                area = cv2.contourArea(approx)
                if area > max_area:
                    max_area = area
                    best_contour = approx

        if best_contour is not None:
            # Sort corners: top-left, top-right, bottom-right, bottom-left
            corners = best_contour.reshape(4, 2)
            return self._sort_corners(corners)

        return None

    def _sort_corners(self, corners: np.ndarray) -> list[tuple[int, int]]:
        """Sort corners in consistent order: TL, TR, BR, BL"""
        # Sum of x+y is smallest for top-left, largest for bottom-right
        # Diff of y-x is smallest for top-right, largest for bottom-left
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

    def create_field_mask(
        self,
        frame_shape: tuple[int, int, int],
        corners: list[tuple[int, int]]
    ) -> np.ndarray:
        """Create a mask for the field area"""
        mask = np.zeros(frame_shape[:2], dtype=np.uint8)
        pts = np.array(corners, dtype=np.int32)
        cv2.fillPoly(mask, [pts], 255)
        return mask

    def clean_cache(self, max_age_hours: int = 24):
        """Remove old cached videos"""
        import time

        current_time = time.time()
        max_age_seconds = max_age_hours * 3600

        for file_path in self.cache_dir.iterdir():
            if file_path.is_file():
                file_age = current_time - file_path.stat().st_mtime
                if file_age > max_age_seconds:
                    file_path.unlink()
