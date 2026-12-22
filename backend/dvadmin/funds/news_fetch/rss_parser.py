
import sys
import requests
from bs4 import BeautifulSoup
import urllib3
import warnings
import re
import time
from datetime import datetime

try:  # BeautifulSoup warns when an XML feed is parsed with the HTML parser
    from bs4 import XMLParsedAsHTMLWarning
    warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)
except Exception:  # noqa: BLE001
    pass

# Suppress insecure request warnings
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

def clean_text(text):
    if not text: return ""
    text = text.strip()
    # html.parser leaves CDATA markers intact; strip them
    text = re.sub(r'^\s*<!\[CDATA\[|\]\]>\s*$', '', text).strip()
    return text

def parse_rss_content(content, source_name, limit=5):
    """
    Parses RSS/Atom content string (XML or HTML) and returns items.
    """
    try:
        # Use html.parser which is built-in and lenient 
        soup = BeautifulSoup(content, 'html.parser')
        
        items = []
        entries = soup.find_all(['item', 'entry'])
        
        for entry in entries:
            # --- Title ---
            title_tag = entry.find('title')
            if not title_tag: continue
            title = clean_text(title_tag.get_text())
            
            # --- Link ---
            link = ""
            link_tag = entry.find('link')
            if link_tag:
                if link_tag.has_attr('href'):
                    link = link_tag['href']
                elif link_tag.get_text(strip=True):
                    link = link_tag.get_text(strip=True)
                if not link:
                    link = str(link_tag.next_sibling).strip()
            
            if not link:
                guid = entry.find('guid')
                if guid and guid.get_text(strip=True).startswith('http'):
                    link = guid.get_text(strip=True)

            # --- Time ---
            pub = entry.find(['pubdate', 'published', 'updated', 'dc:date'])
            time_str = clean_text(pub.get_text()) if pub else ""
            
            # --- Summary / Content ---
            content_encoded = entry.find('content:encoded')
            description = entry.find('description')
            summary = entry.find('summary')
            content = entry.find('content')
            
            raw_summary = ""
            if content_encoded: raw_summary = content_encoded.get_text()
            elif description: raw_summary = description.get_text()
            elif summary: raw_summary = summary.get_text()
            elif content: raw_summary = content.get_text()
            
            soup_desc = BeautifulSoup(raw_summary, 'html.parser')
            _summary_text = soup_desc.get_text(separator=' ', strip=True)
            clean_summary = (_summary_text[:300] + "...") if len(_summary_text) > 300 else _summary_text
            
            # --- Heat ---
            heat = ""
            comments = entry.find('slash:comments')
            if comments:
                heat = f"{comments.get_text(strip=True)} comments"
            
            items.append({
                "source": source_name,
                "title": title,
                "url": link,
                "time": time_str,
                "heat": heat,
                "summary": clean_summary
            })
            if len(items) >= limit: break
            
        return items
    except Exception as e:
        print(f"Content Parse failed: {e}", file=sys.stderr)
        return []

def _html_to_text(raw, max_chars=30000):
    """HTML -> readable text, keeping link URLs and block structure."""
    if not raw:
        return ""
    soup = BeautifulSoup(raw, 'html.parser')
    for tag in soup.find_all(['script', 'style']):
        tag.decompose()
    for a in soup.find_all('a'):
        href = (a.get('href') or '').strip()
        text = a.get_text(' ', strip=True)
        if href.startswith(('http://', 'https://')):
            a.replace_with(f"{text} ({href})" if text else href)
        else:
            a.replace_with(text)
    for tag in soup.find_all(['video', 'img']):
        tag.decompose()
    for tag in soup.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6']):
        tag.insert_before('\n\n## ')
        tag.insert_after('\n')
    for li in soup.find_all('li'):
        li.insert_before('\n- ')
    text = soup.get_text('\n', strip=True)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text[:max_chars]


def parse_rss_content_full(content, source_name, limit=1, max_chars=30000):
    """Like parse_rss_content but keeps the full `content:encoded` body.

    Used by the `ai_daily` source type (CloudFlare-AI-Insight-Daily), whose
    digest lives in content:encoded rather than the short description.
    """
    try:
        soup = BeautifulSoup(content, 'html.parser')
        items = []
        for entry in soup.find_all(['item', 'entry']):
            title_tag = entry.find('title')
            if not title_tag:
                continue
            title = clean_text(title_tag.get_text())
            link = ""
            link_tag = entry.find('link')
            if link_tag:
                if link_tag.has_attr('href'):
                    link = link_tag['href']
                elif link_tag.get_text(strip=True):
                    link = link_tag.get_text(strip=True)
                if not link:
                    link = str(link_tag.next_sibling).strip()
            if not link:
                guid = entry.find('guid')
                if guid and guid.get_text(strip=True).startswith('http'):
                    link = guid.get_text(strip=True)

            pub = entry.find(['pubdate', 'published', 'updated', 'dc:date'])
            time_str = clean_text(pub.get_text()) if pub else ""

            content_encoded = entry.find('content:encoded')
            description = entry.find('description')
            body_html = ""
            if content_encoded:
                body_html = content_encoded.get_text()
            elif description:
                body_html = description.get_text()

            items.append({
                "source": source_name,
                "title": title,
                "url": link,
                "time": time_str,
                "heat": "",
                "summary": _html_to_text(body_html, max_chars=max_chars),
            })
            if len(items) >= limit:
                break
        return items
    except Exception as e:
        print(f"Full RSS parse failed: {e}", file=sys.stderr)
        return []


def fetch_rss_full(url, source_name, limit=1, max_chars=30000):
    """Fetch RSS keeping the full content body (for AI daily digests)."""
    return _fetch_rss(url, lambda content: parse_rss_content_full(content, source_name, limit, max_chars))


def fetch_rss_feed(url, source_name, limit=5):
    """
    Robust RSS/Atom fetcher using BeautifulSoup.
    Handles various feed formats (RSS 2.0, Atom, etc.)
    """
    # User-Agent is critical
    return _fetch_rss(url, lambda content: parse_rss_content(content, source_name, limit))


def _fetch_rss(url, parse):
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8"
    }

    last_error = None
    for attempt in range(3):
        try:
            response = requests.get(url, headers=headers, timeout=15, verify=False)
            response.raise_for_status()
            response.encoding = response.apparent_encoding or 'utf-8'
            return parse(response.content)
        except Exception as e:
            last_error = e
            if attempt < 2:
                time.sleep(1 + attempt)

    print(f"RSS Fetch failed for {url}: {last_error}", file=sys.stderr)
    return []
