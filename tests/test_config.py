from app.config import Settings


def test_llm_disabled_without_key_or_base_url():
    s = Settings(openai_api_key=None, openai_base_url=None, _env_file=None)
    assert s.llm_enabled is False


def test_llm_enabled_with_local_base_url():
    s = Settings(openai_api_key=None, openai_base_url="http://localhost:11434/v1", _env_file=None)
    assert s.llm_enabled is True


def test_llm_enabled_with_api_key():
    s = Settings(openai_api_key="test-key", openai_base_url=None, _env_file=None)
    assert s.llm_enabled is True
