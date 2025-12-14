"""Configuration management"""

import os
from pathlib import Path
from dataclasses import dataclass, field


@dataclass
class Config:
    """Application configuration"""

    # API Keys
    tba_api_key: str = ""

    # Paths
    data_dir: Path = field(default_factory=lambda: Path("./data"))
    output_dir: Path = field(default_factory=lambda: Path("./output"))
    cache_dir: Path = field(default_factory=lambda: Path("./cache"))
    models_dir: Path = field(default_factory=lambda: Path("./models"))

    # Video processing
    frame_interval: float = 0.2  # 200ms = 5 fps
    video_resolution: tuple[int, int] = (1920, 1080)

    # CV settings
    detection_confidence: float = 0.3
    use_gpu: bool = True
    custom_model_path: str | None = None

    # Web server
    host: str = "0.0.0.0"
    port: int = 5000
    debug: bool = False

    @classmethod
    def from_env(cls) -> "Config":
        """Create config from environment variables"""
        config = cls()

        # API keys
        config.tba_api_key = os.environ.get("TBA_API_KEY", "")

        # Paths
        if data_dir := os.environ.get("ROBO_SCOUT_DATA_DIR"):
            config.data_dir = Path(data_dir)
        if output_dir := os.environ.get("ROBO_SCOUT_OUTPUT_DIR"):
            config.output_dir = Path(output_dir)
        if cache_dir := os.environ.get("ROBO_SCOUT_CACHE_DIR"):
            config.cache_dir = Path(cache_dir)
        if models_dir := os.environ.get("ROBO_SCOUT_MODELS_DIR"):
            config.models_dir = Path(models_dir)

        # Video
        if interval := os.environ.get("ROBO_SCOUT_FRAME_INTERVAL"):
            config.frame_interval = float(interval)

        # CV
        if confidence := os.environ.get("ROBO_SCOUT_DETECTION_CONFIDENCE"):
            config.detection_confidence = float(confidence)
        if os.environ.get("ROBO_SCOUT_NO_GPU"):
            config.use_gpu = False
        if model_path := os.environ.get("ROBO_SCOUT_MODEL_PATH"):
            config.custom_model_path = model_path

        # Web
        if host := os.environ.get("ROBO_SCOUT_HOST"):
            config.host = host
        if port := os.environ.get("ROBO_SCOUT_PORT"):
            config.port = int(port)
        if os.environ.get("ROBO_SCOUT_DEBUG"):
            config.debug = True

        return config

    def ensure_dirs(self):
        """Create all required directories"""
        for dir_path in [self.data_dir, self.output_dir, self.cache_dir, self.models_dir]:
            dir_path.mkdir(parents=True, exist_ok=True)
