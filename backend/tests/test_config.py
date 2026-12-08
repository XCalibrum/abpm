# SPDX-License-Identifier: LicenseRef-ABPM
from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core import crypto
from app.core.config import KEY_FILE, Settings


def test_secret_key_file_is_created_once_and_reused(tmp_path):
    s = Settings(env="test", data_dir=str(tmp_path))
    first = s.resolved_secret_key()
    assert len(first) >= 32 and (tmp_path / KEY_FILE).read_text(encoding="utf-8") == first
    assert Settings(env="test", data_dir=str(tmp_path)).resolved_secret_key() == first


def test_configured_key_wins_over_file(tmp_path):
    key = "k" * 40
    assert Settings(env="test", data_dir=str(tmp_path), secret_key=key).resolved_secret_key() == key
    assert not (tmp_path / KEY_FILE).exists()


def test_short_key_is_rejected():
    with pytest.raises(ValidationError):
        Settings(env="test", secret_key="za-krotki")


def test_previous_key_still_decrypts_after_rotation():
    old, new = "a" * 40, "b" * 40
    crypto.configure(old)
    sealed = crypto.seal({"x": 1}, "ctx")
    crypto.configure(new, [old])
    assert crypto.unseal(sealed, "ctx") == {"x": 1} and crypto.needs_rotation(sealed)
    rotated = crypto.rotate(sealed, "ctx")
    crypto.configure(new)
    assert crypto.unseal(rotated, "ctx") == {"x": 1}
