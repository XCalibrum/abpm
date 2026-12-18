# SPDX-License-Identifier: LicenseRef-ABPM
"""A03 — tożsamość (stub bez logowania). Publiczne API modułu."""

from modules.identity import access, folders, groups, library
from modules.identity.access import Visibility
from modules.identity.library import FolderMeta, ResourceMeta, audited_route, move_to_folder
from modules.identity.models import (
    Audited,
    Classified,
    Folder,
    Foldered,
    IdentityProvider,
    Owned,
    ResourceGroupShare,
    ResourceShare,
    Shared,
    User,
    UserGroup,
    UserGroupMember,
    UserRole,
    new_id,
)
from modules.identity.service import (
    DEFAULT_USERNAME,
    ROLE_PERMISSIONS,
    Permission,
    Principal,
    Role,
    ensure_default_user,
    permissions_for,
    principal_for,
    resolve_principal,
)

__all__ = [
    "DEFAULT_USERNAME",
    "ROLE_PERMISSIONS",
    "Audited",
    "Classified",
    "Folder",
    "FolderMeta",
    "Foldered",
    "IdentityProvider",
    "Owned",
    "Permission",
    "Principal",
    "ResourceGroupShare",
    "ResourceMeta",
    "ResourceShare",
    "Role",
    "Shared",
    "User",
    "UserGroup",
    "UserGroupMember",
    "UserRole",
    "Visibility",
    "access",
    "audited_route",
    "ensure_default_user",
    "folders",
    "groups",
    "library",
    "move_to_folder",
    "new_id",
    "permissions_for",
    "principal_for",
    "resolve_principal",
]
