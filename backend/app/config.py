from pydantic_settings import BaseSettings, SettingsConfigDict
from urllib.parse import urlparse

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_env: str = "staging"
    app_secret: str = "unsafe-dev-secret"
    database_url: str = "sqlite:///./local.db"
    vv_workspace_id: str = "64117c4e-95e6-4568-99c4-1473f6dc1261"
    local_dev_user_id: str | None = None
    openai_api_key: str | None = None
    openai_model: str = "gpt-4.1"
    target_production_url: str = "https://valkenburgverhalen.nl"
    allowed_production_hosts: str = "valkenburgverhalen.nl,www.valkenburgverhalen.nl"
    staging_base_url: str = "https://wordpress-1665759-6824869.cloudwaysapps.com"
    staging_allowed_hosts: str = "wordpress-1665759-6824869.cloudwaysapps.com"
    staging_basic_auth_user: str | None = None
    staging_basic_auth_password: str | None = None
    google_application_credentials: str | None = None
    google_oauth_client_id: str | None = None
    google_oauth_client_secret: str | None = None
    google_oauth_redirect_uri: str | None = None
    dashboard_public_url: str = "http://localhost:3000"
    analytics_encryption_key: str | None = None
    ga4_property_id: str | None = None
    gsc_site_url: str | None = None
    crawl_max_pages: int = 40
    crawl_timeout_ms: int = 20000
    max_personas_per_run: int = 5
    import_api_token: str | None = None
    supabase_url: str | None = None
    supabase_publishable_key: str | None = None
    supabase_service_role_key: str | None = None
    snapshot_storage_bucket: str = "vv-private-snapshots"
    snapshot_preview_max_file_bytes: int = 5000000
    supabase_auth_timeout_seconds: float = 5.0
    cors_allowed_origins: str = "http://localhost:3000"
    snapshot_egress_proxy_url: str = "http://egress-proxy:3128"
    snapshot_storage_dir: str = "./snapshots"
    snapshot_preview_base_url: str = "http://localhost:8081"
    snapshot_max_pages: int = 100
    snapshot_max_assets: int = 500
    snapshot_max_bytes: int = 50000000

    @property
    def production_hosts(self):
        return {v.strip().lower() for v in self.allowed_production_hosts.split(",") if v.strip()}

    @property
    def staging_hosts(self):
        return {v.strip().lower() for v in self.staging_allowed_hosts.split(",") if v.strip()}

    def assert_staging_target(self, url: str):
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.hostname not in self.staging_hosts:
            raise ValueError("Only the explicitly allowlisted HTTPS staging host can be scanned.")
        return parsed.hostname

    def assert_production_read_only_target(self, url: str):
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.hostname not in self.production_hosts:
            raise ValueError("Production URL must be HTTPS and match ALLOWED_PRODUCTION_HOSTS.")
        return parsed.hostname

settings = Settings()
