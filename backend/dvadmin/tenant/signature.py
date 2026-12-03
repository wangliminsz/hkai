# -*- coding: utf-8 -*-
"""渠道落款签名解析。

规则: 渠道自定义 sign_name > 渠道公司名 name > 全局 APP_NAME。
"""
from django.conf import settings


def resolve_signature(tenant=None) -> str:
    if tenant is not None:
        sign = (getattr(tenant, "sign_name", "") or "").strip()
        if sign:
            return sign
        name = (getattr(tenant, "name", "") or "").strip()
        if name:
            return name
    return (getattr(settings, "APP_NAME", "") or "").strip() or "Hongkong HK"
