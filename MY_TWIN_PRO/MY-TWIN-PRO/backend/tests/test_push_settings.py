from app.api.routes.push import PushSettingsBody


def test_push_settings_default_to_opt_out():
    settings = PushSettingsBody()
    assert settings.enabled is False
    assert settings.proactive_enabled is False
