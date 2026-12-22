"""Settings load with documented defaults."""

from app.config.settings import Settings


def test_default_pipeline_mode() -> None:
    settings = Settings(_env_file=None)
    assert settings.pipeline_mode == "enforced"
    assert settings.random_seed == 42
    assert settings.app_name == "CampusGuard"
