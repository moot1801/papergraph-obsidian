from __future__ import annotations

import json
import os
import re
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping


PROVIDER_ENV_VARS = {
    "openalex": "OPENALEX_API_KEY",
    "semantic-scholar": "SEMANTIC_SCHOLAR_API_KEY",
}
PROFILE_PATTERN = re.compile(r"^[A-Za-z0-9._-]+$")


class CredentialError(ValueError):
    pass


@dataclass(frozen=True)
class ApiKeySelection:
    key: str | None
    source: str
    profile: str | None = None
    environment_variable: str | None = None

    @property
    def description(self) -> str:
        if self.source == "profile":
            return f"profile/{self.profile}"
        if self.source == "environment":
            return f"environment/{self.environment_variable}"
        return "unauthenticated"


def normalize_provider(value: str) -> str:
    provider = value.strip().lower().replace("_", "-")
    if provider == "s2":
        provider = "semantic-scholar"
    if provider not in PROVIDER_ENV_VARS:
        choices = ", ".join(PROVIDER_ENV_VARS)
        raise CredentialError(f"지원하지 않는 공급자입니다: {value} ({choices})")
    return provider


def validate_profile(value: str) -> str:
    profile = value.strip()
    if not PROFILE_PATTERN.fullmatch(profile):
        raise CredentialError(
            "프로필 이름은 영문자, 숫자, 마침표, 밑줄, 하이픈만 사용할 수 있습니다."
        )
    return profile


def masked_key_fragment(value: str) -> str:
    if len(value) < 6:
        raise CredentialError(
            "API 키가 너무 짧아 일부 문자를 안전하게 표시할 수 없습니다."
        )
    return f"{value[:4]}…{value[-1]}"


def active_conda_credentials_path(
    environ: Mapping[str, str] | None = None,
) -> Path | None:
    values = environ if environ is not None else os.environ
    prefix = values.get("CONDA_PREFIX")
    if not prefix:
        return None
    return Path(prefix) / "etc" / "papergraph" / "credentials.json"


class CredentialStore:
    def __init__(self, path: Path):
        self.path = path

    @classmethod
    def for_active_conda(cls) -> "CredentialStore":
        path = active_conda_credentials_path()
        if path is None:
            raise CredentialError(
                "활성 Conda 환경이 없습니다. conda activate papergraph 후 실행하세요."
            )
        return cls(path)

    @staticmethod
    def _empty() -> dict:
        return {"version": 1, "providers": {}}

    def load(self) -> dict:
        if not self.path.exists():
            return self._empty()
        mode = stat.S_IMODE(self.path.stat().st_mode)
        if mode & 0o077:
            raise CredentialError(
                f"API 키 파일 권한이 안전하지 않습니다: {self.path} "
                "(chmod 600 필요)"
            )
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise CredentialError(f"API 키 파일을 읽지 못했습니다: {self.path}") from error
        if value.get("version") != 1 or not isinstance(value.get("providers"), dict):
            raise CredentialError(f"지원하지 않는 API 키 파일 형식입니다: {self.path}")
        return value

    def _save(self, value: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.path.parent, 0o700)
        descriptor, temporary = tempfile.mkstemp(
            prefix=f".{self.path.name}.", dir=self.path.parent
        )
        try:
            os.fchmod(descriptor, 0o600)
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True)
                handle.write("\n")
            os.replace(temporary, self.path)
            os.chmod(self.path, 0o600)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def profiles(self, provider: str) -> list[str]:
        provider = normalize_provider(provider)
        section = self.load()["providers"].get(provider) or {}
        return sorted((section.get("keys") or {}).keys())

    def active_profile(self, provider: str) -> str | None:
        provider = normalize_provider(provider)
        section = self.load()["providers"].get(provider) or {}
        active = section.get("active")
        if active is None:
            return None
        if active not in (section.get("keys") or {}):
            raise CredentialError(f"{provider} 활성 프로필을 찾을 수 없습니다: {active}")
        return str(active)

    def active_key(self, provider: str) -> str | None:
        provider = normalize_provider(provider)
        value = self.load()
        section = value["providers"].get(provider) or {}
        active = section.get("active")
        keys = section.get("keys") or {}
        if active is None:
            return None
        if active not in keys:
            raise CredentialError(f"{provider} 활성 프로필을 찾을 수 없습니다: {active}")
        return str(keys[active])

    def key(self, provider: str, profile: str) -> str:
        provider = normalize_provider(provider)
        profile = validate_profile(profile)
        section = self.load()["providers"].get(provider) or {}
        keys = section.get("keys") or {}
        if profile not in keys:
            raise CredentialError(f"등록되지 않은 프로필입니다: {provider}/{profile}")
        return str(keys[profile])

    def masked_key(self, provider: str, profile: str | None = None) -> tuple[str, str]:
        provider = normalize_provider(provider)
        selected_profile = validate_profile(profile) if profile else self.active_profile(provider)
        if selected_profile is None:
            raise CredentialError(f"{provider}: 활성 프로필이 없습니다.")
        return selected_profile, masked_key_fragment(
            self.key(provider, selected_profile)
        )

    def add(self, provider: str, profile: str, key: str, *, force: bool = False) -> None:
        provider = normalize_provider(provider)
        profile = validate_profile(profile)
        secret = key.strip()
        if not secret:
            raise CredentialError("빈 API 키는 등록할 수 없습니다.")
        value = self.load()
        section = value["providers"].setdefault(
            provider, {"active": None, "keys": {}}
        )
        keys = section.setdefault("keys", {})
        if profile in keys and not force:
            raise CredentialError(
                f"이미 등록된 프로필입니다: {provider}/{profile} (--force로 교체)"
            )
        keys[profile] = secret
        if not section.get("active"):
            section["active"] = profile
        self._save(value)

    def use(self, provider: str, profile: str) -> None:
        provider = normalize_provider(provider)
        profile = validate_profile(profile)
        value = self.load()
        section = value["providers"].get(provider) or {}
        if profile not in (section.get("keys") or {}):
            raise CredentialError(f"등록되지 않은 프로필입니다: {provider}/{profile}")
        section["active"] = profile
        self._save(value)

    def remove(self, provider: str, profile: str) -> None:
        provider = normalize_provider(provider)
        profile = validate_profile(profile)
        value = self.load()
        section = value["providers"].get(provider) or {}
        keys = section.get("keys") or {}
        if profile not in keys:
            raise CredentialError(f"등록되지 않은 프로필입니다: {provider}/{profile}")
        del keys[profile]
        if section.get("active") == profile:
            section["active"] = sorted(keys)[0] if keys else None
        self._save(value)


def resolve_api_key(
    provider: str,
    *,
    store: CredentialStore | None = None,
    environ: Mapping[str, str] | None = None,
) -> str | None:
    return resolve_api_key_selection(
        provider, store=store, environ=environ
    ).key


def resolve_api_key_selection(
    provider: str,
    *,
    store: CredentialStore | None = None,
    environ: Mapping[str, str] | None = None,
) -> ApiKeySelection:
    provider = normalize_provider(provider)
    values = environ if environ is not None else os.environ
    selected_store = store
    if selected_store is None:
        path = active_conda_credentials_path(values)
        if path is not None and path.exists():
            selected_store = CredentialStore(path)
    if selected_store is not None:
        profile = selected_store.active_profile(provider)
        selected = selected_store.active_key(provider)
        if selected and profile:
            return ApiKeySelection(selected, "profile", profile=profile)
    environment_variable = PROVIDER_ENV_VARS[provider]
    environment_key = values.get(environment_variable)
    if environment_key:
        return ApiKeySelection(
            environment_key,
            "environment",
            environment_variable=environment_variable,
        )
    return ApiKeySelection(None, "unauthenticated")
