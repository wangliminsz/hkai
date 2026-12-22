# -*- coding: utf-8 -*-
"""初始化默认新闻源(内置: 华尔街见闻/36氪/腾讯/Hacker News)。幂等。"""
from django.core.management.base import BaseCommand

from dvadmin.funds.models import NewsSource

SEED = [
    ("华尔街见闻", "builtin", "wallstreetcn", 30, 1),
    ("36氪", "builtin", "36kr", 20, 2),
    ("腾讯新闻", "builtin", "tencent", 15, 3),
    ("Hacker News", "builtin", "hackernews", 10, 4),
    ("香港保险业联会", "builtin", "hkfi", 10, 6),
    ("友邦香港", "builtin", "aia", 10, 7),
    ("保诚香港", "builtin", "prudential", 10, 8),
    ("AXA 安盛", "builtin", "axa", 10, 9),
    ("万通保险", "builtin", "yflife", 10, 10),
    ("万通保险新闻稿", "builtin", "yflife_news", 10, 11),
]

AI_SEED = [
    ("AI洞察日报", "ai_daily",
     "https://justlovemaki.github.io/CloudFlare-AI-Insight-Daily/rss.xml,"
     "https://cdn.jsdelivr.net/gh/justlovemaki/CloudFlare-AI-Insight-Daily@book/rss.xml,"
     "https://raw.githubusercontent.com/justlovemaki/CloudFlare-AI-Insight-Daily/book/rss.xml",
     1, 1),
]


class Command(BaseCommand):
    help = "初始化默认新闻源"

    def handle(self, *args, **options):
        for name, kind, value, limit, sort in SEED:
            obj, created = NewsSource.objects.get_or_create(
                kind=kind, value=value,
                defaults={"name": name, "limit": limit, "sort": sort, "enabled": True,
                          "category": "finance"},
            )
            self.stdout.write(("created " if created else "exists  ") + f"{name} ({value})")
        for name, kind, value, limit, sort in AI_SEED:
            obj, created = NewsSource.objects.get_or_create(
                kind=kind, value=value,
                defaults={"name": name, "limit": limit, "sort": sort, "enabled": True,
                          "category": "ai"},
            )
            if not created and obj.category != "ai":
                obj.category = "ai"
                obj.save(update_fields=["category"])
            self.stdout.write(("created " if created else "exists  ") + f"{name} ({value}) [ai]")
        self.stdout.write(self.style.SUCCESS("新闻源初始化完成"))
