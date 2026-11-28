"""Application configuration loaded from environment variables."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings are read from environment variables or a .env file.

    All data source URLs default to the verified free HK open data
    endpoints and can be overridden via env vars prefixed TRAFFIC_PLAN_.
    No API keys are required for any of these sources.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="TRAFFIC_PLAN_",
        extra="ignore",
    )

    # KMB / Long Win Bus (JSON, no key)
    kmb_api_base: str = "https://data.etabus.gov.hk/v1/transport/kmb"

    # Citybus (JSON, no key)
    citybus_api_base: str = "https://rt.data.gov.hk/v2/transport/citybus"

    # Transport Department — special traffic news (XML, no key)
    traffic_news_url: str = "https://www.td.gov.hk/en/special_news/trafficnews.xml"

    # Transport Department — traffic detector data (XML + CSV, no key)
    traffic_detector_raw_url: str = (
        "https://resource.data.one.gov.hk/td/traffic-detectors/rawSpeedVol-all.xml"
    )
    traffic_detector_info_url: str = (
        "https://static.data.gov.hk/td/traffic-data-strategic-major-roads/"
        "info/traffic_speed_volume_occ_info.csv"
    )

    # Transport Department — processed road segment speeds (XML, no key)
    traffic_segment_speed_url: str = (
        "https://resource.data.one.gov.hk/td/traffic-detectors/irnAvgSpeed-all.xml"
    )
    traffic_segment_info_url: str = (
        "https://static.data.gov.hk/td/traffic-data-strategic-major-roads/"
        "info/speed_segments_info.csv"
    )

    # Transport Department — road network v2 (KMZ static reference, no key)
    road_network_base: str = "https://static.data.gov.hk/td/road-network-v2"
    speed_limit_kmz: str = "SPEED_LIMIT.kmz"
    bus_only_lane_kmz: str = "BUS_ONLY_LANE.kmz"

    # CSDI / Lands Department — map API (no key for basic queries)
    map_api_base: str = "https://mapapi.hkmapservice.gov.hk/"

    # Transport Department — monthly passenger volume (CSV, no key)
    passenger_volume_url: str = "https://www.td.gov.hk/datagovhk_tis/mttd-csv/en/table21s_eng.csv"

    # HK Bus Crawling — consolidated routes+fares+stops JSON (free, daily update)
    # Covers KMB, CTB, NLB, GMB, MTR. Source: https://github.com/hkbus/hk-bus-crawling
    route_fare_url: str = "https://data.hkbus.app/routeFareList.min.json"

    # HTTP client settings
    http_timeout_sec: float = 15.0
    http_user_agent: str = "traffic-plan/0.1"

    # API server
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    # Feedback storage path (local dev default)
    feedback_store_path: str = "data_cache/feedback"


settings = Settings()
