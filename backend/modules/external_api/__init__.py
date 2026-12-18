# SPDX-License-Identifier: LicenseRef-ABPM
"""A35 — API zewnętrzne i OAuth użytkownika dla aplikacji (pulpit, poczta, Salesforce). Publiczne API modułu."""

from modules.external_api.clients import CLIENTS, SCOPES
from modules.external_api.models import ExtAuthCode, ExtGrant

__all__ = ["CLIENTS", "SCOPES", "ExtAuthCode", "ExtGrant"]
