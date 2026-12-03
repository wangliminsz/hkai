from __future__ import annotations

from rest_framework.permissions import BasePermission

INTERNAL_ROLE_KEY = "internal"


def role_keys(user) -> set[str]:
    try:
        return set(user.role.values_list("key", flat=True))
    except Exception:  # noqa: BLE001
        return set()


def is_superuser(user) -> bool:
    return bool(user and getattr(user, "is_authenticated", False)
                and getattr(user, "is_superuser", False))


def is_internal(user) -> bool:
    """超管或拥有平台级 internal 角色。"""
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if getattr(user, "is_superuser", False):
        return True
    return INTERNAL_ROLE_KEY in role_keys(user)


def is_tenant_manager(user) -> bool:
    return "tenant_manager" in role_keys(user)


def user_tenant_id(user) -> int | None:
    return getattr(user, "tenant_id", None) or None


def proposal_scope(user) -> str | None:
    """平台范围(platform) 还是渠道范围(tenant)；无权限返回 None。

    双重角色（渠道经理 + internal）优先按渠道处理，避免串用平台账号。
    """
    if not user or not getattr(user, "is_authenticated", False):
        return None
    if getattr(user, "is_superuser", False):
        return "platform"
    if user_tenant_id(user):
        return "tenant"
    if is_internal(user):
        return "platform"
    return None


def tenant_proposal_enabled(user) -> bool:
    """渠道是否已被超管开通计划书生成菜单。"""
    tenant = getattr(user, "tenant", None)
    return bool(tenant is not None and getattr(tenant, "proposal_enabled", False))


def can_generate(user) -> bool:
    """是否可提交计划书生成任务。"""
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if getattr(user, "is_superuser", False):
        return True
    if user_tenant_id(user):
        if not tenant_proposal_enabled(user):
            return False
        return is_tenant_manager(user) or bool(getattr(user, "can_generate_proposal", False))
    return is_internal(user)


def can_manage_portals(user) -> bool:
    """是否可维护本渠道保险公司账号（仅渠道经理, 且渠道已开通计划书生成）。"""
    return bool(user_tenant_id(user)) and is_tenant_manager(user) and tenant_proposal_enabled(user)


class InternalPermission(BasePermission):
    message = "仅内部用户可生成计划书"

    def has_permission(self, request, view):
        return is_internal(getattr(request, "user", None))


class ProposalAccessPermission(BasePermission):
    message = "没有计划书生成权限"

    def has_permission(self, request, view):
        return can_generate(getattr(request, "user", None))


class TenantManagerPermission(BasePermission):
    message = "需要渠道经理权限"

    def has_permission(self, request, view):
        return can_manage_portals(getattr(request, "user", None))
