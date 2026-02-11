#!/usr/bin/env python3
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any, Literal, Optional, Tuple

import requests

Mode = Literal["plain", "html"]


@dataclass
class Cfg:
    base_url: str
    tenant: str
    cookie_header: str
    book_id: str
    size_mb: float
    mode: Mode
    title: str
    index: int
    parent_topic_id: Optional[str] = None
    timeout_s: int = 180


def prompt(msg: str, default: Optional[str] = None) -> str:
    raw = input(msg).strip()
    return default if (raw == "" and default is not None) else raw


def prompt_int(msg: str, default: int) -> int:
    while True:
        raw = input(f"{msg} (default {default}): ").strip()
        if raw == "":
            return default
        try:
            v = int(raw)
            if v < 0:
                print("Enter 0 or a positive integer.")
                continue
            return v
        except ValueError:
            print("Invalid integer.")


def prompt_float(msg: str, default: float) -> float:
    while True:
        raw = input(f"{msg} (default {default}): ").strip()
        if raw == "":
            return default
        try:
            v = float(raw)
            if v <= 0:
                print("Enter a positive number.")
                continue
            return v
        except ValueError:
            print("Invalid number.")


def prompt_mode() -> Mode:
    while True:
        raw = input("Mode: [p]lain or [h]tml? (default p): ").strip().lower()
        if raw in ("", "p"):
            return "plain"
        if raw == "h":
            return "html"
        print("Choose 'p' or 'h'.")


def build_payload(size_mb: float, mode: Mode) -> str:
    target = int(size_mb * 1024 * 1024)
    if mode == "plain":
        return "A" * target

    # safe HTML 
    header = "<div>\n"
    footer = "\n</div>"
    chunk = "<p>" + ("A" * 1000) + "</p>\n"

    parts = [header]
    cur = len(header)

    while cur + len(chunk) + len(footer) <= target:
        parts.append(chunk)
        cur += len(chunk)

    remaining = target - (cur + len(footer))
    if remaining > 0:
        overhead = len("<p></p>\n")
        if remaining >= overhead:
            parts.append("<p>" + ("A" * (remaining - overhead)) + "</p>\n")
        else:
            parts.append("A" * remaining)

    parts.append(footer)
    s = "".join(parts)

    if len(s) > target:
        s = s[:target]
    elif len(s) < target:
        s += "A" * (target - len(s))
    return s


def make_session(cookie_header: str) -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Origin": "https://sandbox.fluidtopics.net",
        "Referer": "https://sandbox.fluidtopics.net/",
        "User-Agent": "ft-personal-topics-test/1.0",
        "Cookie": cookie_header,
    })
    return s


def extract_ids_from_post(resp_json: Any) -> Tuple[Optional[str], Optional[str], Optional[str]]:
 
    content_id = None
    toc_id = None
    generic_id = None

    if isinstance(resp_json, dict):
        # common
        for k in ("contentId", "id", "topicId", "uuid"):
            v = resp_json.get(k)
            if isinstance(v, str) and v:
                generic_id = generic_id or v
        #sometimes nested
        link = resp_json.get("link") or resp_json.get("topic", {}).get("link") if isinstance(resp_json.get("topic"), dict) else None
        if isinstance(link, dict):
            v = link.get("contentId")
            if isinstance(v, str) and v:
                content_id = v
        for k in ("contentId", "tocId"):    #    sometimes returns both ids plainly
            v = resp_json.get(k)
            if isinstance(v, str) and v:
                if k == "contentId":
                    content_id = v
                else:
                    toc_id = v

        # sometimes nested
        for k in ("topic", "data", "result"):
            v = resp_json.get(k)
            if isinstance(v, dict):
                if not content_id and isinstance(v.get("contentId"), str):
                    content_id = v.get("contentId")
                if not toc_id and isinstance(v.get("tocId"), str):
                    toc_id = v.get("tocId")
                # deeper link
                lk = v.get("link")
                if isinstance(lk, dict) and not content_id and isinstance(lk.get("contentId"), str):
                    content_id = lk.get("contentId")

    return content_id, toc_id, generic_id


def post_create_topic(sess: requests.Session, cfg: Cfg, text: str) -> Tuple[requests.Response, Optional[str], Optional[str]]:
    url = f"{cfg.base_url}{cfg.tenant}/internal/api/webapp/personal/topics"
    body = {"title": cfg.title, "text": text}
    r = sess.post(url, data=json.dumps(body), timeout=cfg.timeout_s)

    content_id = None
    toc_id = None
    try:
        j = r.json()
        content_id, toc_id, _ = extract_ids_from_post(j)
    except Exception:
        pass

    return r, content_id, toc_id


def get_book_toc(sess: requests.Session, cfg: Cfg) -> dict:
 
    url = f"{cfg.base_url}{cfg.tenant}/internal/api/webapp/personal/books/{cfg.book_id}"
    r = sess.get(url, timeout=60)
    r.raise_for_status()
    return r.json() if r.headers.get("content-type", "").startswith("application/json") else {}


def find_toc_id_in_move_response(move_response_json: Any) -> Optional[str]:

    if not isinstance(move_response_json, dict):
        return None
    toc = move_response_json.get("toc")
    if not isinstance(toc, list):
        return None

    return None


def put_move_node(sess: requests.Session, cfg: Cfg, toc_id: str) -> requests.Response:
    url = (
        f"{cfg.base_url}{cfg.tenant}/internal/api/webapp/personal/books/"
        f"{cfg.book_id}/nodes/{toc_id}/actions/move"
    )
    body = {"parentTopicId": cfg.parent_topic_id, "index": cfg.index}
    return sess.put(url, data=json.dumps(body), timeout=cfg.timeout_s)


def main() -> int:
    print("\n=== FT Personal Topic → Attach to Personal Book (sandbox) ===\n")
    base_url = prompt("Base URL (default https://sandbox.fluidtopics.net): ", "https://sandbox.fluidtopics.net").rstrip("/")
    tenant = prompt("Tenant prefix (default /genetecpentest): ", "/genetecpentest")
    if not tenant.startswith("/"):
        tenant = "/" + tenant

    cookie = prompt("Cookie header (from DevTools): ")
    if "FT_SESSION=" not in cookie:
        print("ERROR: Cookie header must include FT_SESSION.")
        return 1

    book_id = prompt("Personal Book ID (mapId): ")
    if not book_id:
        print("ERROR: bookId required.")
        return 1

    size_mb = prompt_float("Payload size in MB", 5.0)
    mode = prompt_mode()
    title = prompt("Topic title (e.g. 'Api payload 20MB'): ", f"Api payload {size_mb:g}MB")
    index = prompt_int("Insert index in book TOC (0-based)", 0)

    cfg = Cfg(
        base_url=base_url,
        tenant=tenant,
        cookie_header=cookie,
        book_id=book_id,
        size_mb=size_mb,
        mode=mode,
        title=title,
        index=index,
    )

    sess = make_session(cfg.cookie_header)

    print("\nGenerating payload...")
    text = build_payload(cfg.size_mb, cfg.mode)
    print(f"Payload size: {len(text)/(1024*1024):.2f} MiB")

    # 1) Create topic
    print("\n[1/2] POST create topic...")
    t0 = time.time()
    r, content_id, toc_id = post_create_topic(sess, cfg, text)
    dt = time.time() - t0
    print(f"POST status={r.status_code} time={dt:.2f}s resp_bytes={len(r.content or b'')}")

    if r.status_code >= 400:
        print("POST error snippet:", (r.text or "")[:500])
        return 2


    if not toc_id:
        print("\nWARNING: Could not extract tocId from POST response.")
        print("Next step: we must capture the POST response JSON shape or find tocId by listing nodes.")
        print("Tip: in DevTools, open the POST response body and look for 'tocId' / 'nodeId'.")
        print("POST response snippet:", (r.text or "")[:500])
        return 3

    print(f"Extracted ids: tocId={toc_id} contentId={content_id}")

    
    print("\n[2/2] PUT move node into book TOC...")
    t1 = time.time()
    m = put_move_node(sess, cfg, toc_id)
    dt2 = time.time() - t1
    print(f"PUT status={m.status_code} time={dt2:.2f}s resp_bytes={len(m.content or b'')}")

    if m.status_code >= 400:
        print("MOVE error snippet:", (m.text or "")[:500])
        return 4

    try:
        mj = m.json()
        found = False
        toc = mj.get("toc") if isinstance(mj, dict) else None
        if isinstance(toc, list):
            for node in toc:
                topic = node.get("topic") if isinstance(node, dict) else None
                if isinstance(topic, dict) and topic.get("title") == cfg.title:
                    found = True
                    break
        print(f"\nVerify in move response TOC: title_found={found}")
    except Exception:
        pass

    print("\n Done.")
    print("Now open the personal book in UI and check read/list performance, watch Network for 5xx.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
