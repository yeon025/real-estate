"""외부 조사 Tool 3개(search_news / search_policy / get_economic_data)의 실제 구현.
외부 API 호출 자체는 app/services/* 가 담당하고, 여기서는 결과 정제(HTML 제거, 날짜 파싱, 중복 제거,
관련성 필터)와 '확인되지 않은 것은 확인되지 않았다고 표시'하는 규칙을 담당한다."""

import html
import re
from datetime import date, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

from app.analysis import policy_text
from app.analysis.internal_data import ToolArgumentError, parse_date
from app.services import ecos_service, molit_press_service, naver_search_service, policy_news_service

_TAG_RE = re.compile(r"<[^>]+>")
_TOKEN_RE = re.compile(r"[0-9A-Za-z가-힣]{2,}")
MIN_RELEVANCE = 0.5
MAX_RESULTS_CAP = 10
NEWS_PAGES = 2  # 뉴스 1회 검색당 최대 API 호출 수 (display 100 x 2)

# 정부 공식 출처로 인정하는 도메인. 네이버 웹문서 검색 결과 중 이 도메인만 '정책 자료'로 돌려준다.
OFFICIAL_DOMAIN_SUFFIXES = (".go.kr",)
# korea.kr = 정책브리핑(정부 공식 보도자료/정책 뉴스). .go.kr 도메인이 아니라서 따로 허용한다.
OFFICIAL_DOMAINS = {"bok.or.kr", "www.bok.or.kr", "korea.kr", "www.korea.kr"}


def _clean(text: str | None) -> str:
    return html.unescape(_TAG_RE.sub("", text or "")).strip()


def _parse_pub_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return parsedate_to_datetime(value).date()
    except (TypeError, ValueError):
        return None


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def is_official_host(host: str) -> bool:
    return host in OFFICIAL_DOMAINS or host.endswith(OFFICIAL_DOMAIN_SUFFIXES)


def _relevance(query: str, text: str) -> float:
    tokens = set(_TOKEN_RE.findall(query))
    if not tokens:
        return 1.0
    return sum(1 for t in tokens if t in text) / len(tokens)


def _title_key(title: str) -> str:
    return re.sub(r"[^0-9A-Za-z가-힣]", "", title)[:25]


def _resolve_range(date_from: str | None, date_to: str | None) -> tuple[date | None, date | None]:
    start = parse_date(date_from, end=False) if date_from else None
    end = parse_date(date_to, end=True) if date_to else None
    if start and end and start > end:
        raise ToolArgumentError(f"date_from({start})이 date_to({end})보다 늦습니다.")
    return start, end


def _validate_query(query: str) -> str:
    query = (query or "").strip()
    if len(query) < 2:
        raise ToolArgumentError("query는 2자 이상이어야 합니다.")
    if len(query) > 100:
        raise ToolArgumentError("query는 100자 이하여야 합니다.")
    return query


def _api_failure(result: dict, what: str) -> dict:
    reason = {
        "not_configured": f"{what} API 인증키가 서버에 설정되지 않았습니다.",
        "connection_error": f"{what} API에 연결하지 못했습니다.",
        "http_error": f"{what} API가 오류 응답을 반환했습니다(HTTP {result.get('status_code')}).",
        "invalid_response": f"{what} API 응답을 해석하지 못했습니다.",
        "api_error": f"{what} API가 오류를 반환했습니다({result.get('code')}).",
    }.get(result.get("error"), f"{what} API 호출에 실패했습니다.")
    return {"status": "error", "error_type": result.get("error"), "notes": [reason], "items": []}


async def search_news(
    query: str,
    date_from: str | None = None,
    date_to: str | None = None,
    max_results: int = 5,
) -> dict:
    query = _validate_query(query)
    start, end = _resolve_range(date_from, date_to)
    max_results = max(1, min(max_results, MAX_RESULTS_CAP))

    raw_items: list[dict] = []
    for page in range(NEWS_PAGES):
        result = await naver_search_service.search_news(query, display=100, start=1 + page * 100)
        if not result["ok"]:
            if raw_items:  # 일부 페이지만 실패 - 받은 것까지는 사용
                break
            return _api_failure(result, "네이버 뉴스")
        raw_items.extend(result["items"])
        if len(result["items"]) < 100:
            break

    seen_urls, seen_titles = set(), set()
    candidates = []
    out_of_range = low_relevance = 0
    for raw in raw_items:
        title, desc = _clean(raw.get("title")), _clean(raw.get("description"))
        url = raw.get("originallink") or raw.get("link") or ""
        published = _parse_pub_date(raw.get("pubDate"))
        if (start or end) and published is not None:
            if (start and published < start) or (end and published > end):
                out_of_range += 1
                continue
        if url in seen_urls or _title_key(title) in seen_titles:
            continue
        score = _relevance(query, f"{title} {desc}")
        if score < MIN_RELEVANCE:
            low_relevance += 1
            continue
        seen_urls.add(url)
        seen_titles.add(_title_key(title))
        candidates.append((score, published or date.min, {
            "title": title,
            "published_date": published.isoformat() if published else None,
            "url": url,
            "summary": desc,
            "publisher_host": _host(url),
        }))

    candidates.sort(key=lambda c: (c[0], c[1]), reverse=True)
    items = [c[2] for c in candidates[:max_results]]
    notes = [
        "뉴스 기사는 같은 시기에 보도된 자료일 뿐, 가격 변동의 직접적인 원인이라는 증거가 아닙니다.",
        "네이버 뉴스 검색 API는 날짜 필터가 없어 검색 결과를 받은 뒤 기간으로 거릅니다. 오래된 기간의 기사는 검색 결과에 적게 나올 수 있습니다.",
    ]
    if not items:
        notes.append(
            f"조건에 맞는 기사를 찾지 못했습니다 (기간 밖 {out_of_range}건, 관련성 낮음 {low_relevance}건 제외)."
        )
    elif len(items) < 3:
        notes.append("검색된 기사가 적어 근거로 삼기에는 부족할 수 있습니다.")
    return {
        "status": "ok" if items else "no_data",
        "query": query,
        "period": {"from": start.isoformat() if start else None, "to": end.isoformat() if end else None},
        "source_type": "news",
        "items": items,
        "notes": notes,
    }


OFFICIAL_ORG_BY_HOST = {
    "molit.go.kr": "국토교통부", "fsc.go.kr": "금융위원회", "fss.or.kr": "금융감독원", "moef.go.kr": "기획재정부",
    "mois.go.kr": "행정안전부", "bok.or.kr": "한국은행", "korea.kr": "정책브리핑(정부 공식)", "hf.go.kr": "한국주택금융공사",
    "lh.or.kr": "한국토지주택공사", "reb.or.kr": "한국부동산원",
}
POLICY_MAX_RESULTS = 5
POLICY_ANSWER_GUIDE = (
    "정책은 발표일(announced_at)과 시행일(effective_at)을 구분하고, 시행일이 null이면 시행 여부를 확인하지 못했다고 쓴다. "
    "region_match가 matched가 아니면 이 단지에 적용된다고 쓰지 않는다. 정책 사실에는 원문 source_url이 있는 출처(source_id)를 붙인다. "
    "정책이 가격 변동과 같은 시기였다는 이유만으로 원인이라고 단정하지 않는다."
)
NEWS_BODY_MIN_RELEVANCE = 0.6  # 기사는 본문이 길어 단어 하나만 걸려도 통과하기 쉽다 -> 검색어 단어의 60% 이상(2단어면 둘 다)
POLICY_DEFAULT_MONTHS = 12
MIN_MOLIT_RESULTS_BEFORE_FALLBACK = 2


def _org_from_host(host: str) -> str:
    for suffix, name in OFFICIAL_ORG_BY_HOST.items():
        if host == suffix or host.endswith("." + suffix):
            return name
    return host


def _policy_item(
    *, title, organization, department, announced_at, text, policy_type, summary, summary_basis, url, kind, content_fetched,
    region: tuple[str | None, str | None],
) -> dict:
    effective_at = policy_text.extract_effective_date(text)
    targets = policy_text.extract_target_regions(text)
    return {
        "title": title,
        "organization": organization,
        "department": department,
        "announced_at": announced_at,  # 발표(게시)일
        "effective_at": effective_at,  # 시행일 - 텍스트에 연도까지 명시된 경우에만, 아니면 null
        "implementation_status": policy_text.implementation_status(effective_at),
        "target_region": targets,
        "region_match": policy_text.region_match(text, targets, *region),
        "policy_type": policy_type,
        "summary": summary,
        "summary_basis": summary_basis,
        "source_url": url,
        "source_kind": kind,
        "content_fetched": content_fetched,
    }


def _tokens(query: str) -> list[str]:
    seen: list[str] = []
    for t in _TOKEN_RE.findall(query):
        if t not in seen:
            seen.append(t)
    return seen


async def _search_molit_press(
    query: str, start: date, end: date, section: str, region: tuple[str | None, str | None], limit: int
) -> tuple[list[dict], dict]:
    """국토교통부 보도자료 게시판 검색. 전체 문구로 먼저 찾고, 없으면 핵심 단어로 나눠서 다시 찾는다."""
    tokens = _tokens(query)
    attempts = [query] + (sorted(tokens, key=len, reverse=True)[:2] if len(tokens) > 1 else [])
    section_arg = None if section == "전체" else section
    rows: dict[str, dict] = {}
    meta = {"requests": 0, "total_for_full_query": None, "error": None}

    async with molit_press_service.MolitSession() as session:
        for idx, kw in enumerate(attempts):
            listing = await session.search_list(kw, start.isoformat(), end.isoformat(), section_arg)
            if not listing["ok"]:
                meta["error"] = listing["error"]
                break
            if idx == 0:
                meta["total_for_full_query"] = listing["total"]
            for row in listing["items"]:
                rows.setdefault(row["id"], row)
            if len(rows) >= limit:
                break

        ranked = sorted(
            rows.values(),
            key=lambda r: (_relevance(query, r["title"]), r["date"]),
            reverse=True,
        )[:limit]
        items = []
        for row in ranked:
            detail = await session.fetch_detail(row["id"])
            d = detail if detail["ok"] else None
            points = d["summary_points"] if d else []
            summary = " / ".join(points) if points else None
            text = f"{row['title']} {summary or ''}"
            if _relevance(query, text) == 0:  # 검색어가 제목·요약 어디에도 없으면 관련 자료로 보지 않는다
                continue
            items.append(
                _policy_item(
                    title=(d and d["title"]) or row["title"],
                    organization="국토교통부",
                    department=d["department"] if d else None,
                    announced_at=((d and d["registered_at"]) or row["date"] or "")[:10] or None,
                    text=text,
                    policy_type=row["field"] or None,
                    summary=summary,  # 상세 페이지에 게시된 요약 원문. 생성/보완하지 않는다.
                    summary_basis="official_page_summary" if summary else None,
                    url=row["url"],
                    kind="molit_press_release",
                    content_fetched=bool(d),
                    region=region,
                )
            )
        meta["requests"] = session.requests
    return items, meta


def _news_scan_range(start: date | None, end: date | None, around: date | None, explicit_period: bool) -> tuple[date, date] | None:
    """정책뉴스 API는 3일 창 x 최대 10회(30일)만 훑는다. 어느 30일을 볼지는 추측하지 않고, 명시된 경우에만 정한다.
    - around_date가 있으면 그 전후 15일, - 기간이 30일 이내로 명시됐으면 그 기간. 그 외(긴 기간/미지정)는 None(조회 안 함)."""
    today = date.today()
    if around is not None:
        half = policy_news_service.MAX_DAYS // 2
        s, e = around - timedelta(days=half), around + timedelta(days=half - 1)
    elif explicit_period and start and end and (end - start).days + 1 <= policy_news_service.MAX_DAYS:
        s, e = start, end
    else:
        return None
    e = min(e, today)
    return (s, e) if s <= e else None


async def _search_policy_news(
    query: str, scan: tuple[date, date], organization: str | None, region: tuple[str | None, str | None], limit: int
) -> tuple[list[dict], dict]:
    """정책브리핑 정책뉴스(공식 기사). 키워드/부처 필터는 API가 없어서 받은 기사에서 로컬로 거른다. 본문이 있어 시행일·지역을 본문에서 찾는다."""
    fetched = await policy_news_service.fetch_range(*scan)
    meta = {"requests": fetched.get("requests", 0), "error": None if fetched["ok"] else fetched["error"], "failed_windows": fetched.get("failed_windows", []), "scanned": 0}
    if not fetched["ok"]:
        return [], meta
    meta["scanned"] = len(fetched["items"])

    candidates = []
    for n in fetched["items"]:
        minister = n["minister"]
        if organization and not ((minister and organization in minister) or organization in n["body"][:300]):
            continue
        lead_text = f"{n['title']} {' '.join(n['subtitles'])}"
        full_text = f"{lead_text} {n['body']}"
        score = _relevance(query, full_text)
        if score < NEWS_BODY_MIN_RELEVANCE:
            continue
        title_score = _relevance(query, lead_text)
        # 지역은 본문 전체에서 찾으면 '서울에서 열린 행사' 같은 문구에 오탐하므로 제목·부제·본문 앞부분만 본다.
        region_text = f"{lead_text} {n['body'][:500]}"
        summary = " / ".join(n["subtitles"]) or (n["body"][:200] or None)
        item = _policy_item(
            title=n["title"], organization=minister or "정책브리핑(부처 미표기)", department=None,
            announced_at=n["approved"].isoformat() if n["approved"] else None,
            text=region_text, policy_type=None, summary=summary,
            summary_basis=("official_article_subtitle" if n["subtitles"] else "official_article_body_excerpt") if summary else None,
            url=n["url"], kind="policy_briefing_news", content_fetched=True, region=region,
        )
        # 시행일은 본문 전체에서 연도까지 명시된 경우만 찾는다.
        eff = policy_text.extract_effective_date(full_text)
        item["effective_at"] = eff
        item["implementation_status"] = policy_text.implementation_status(eff)
        candidates.append((title_score, score, n["approved"] or date.min, item))
    candidates.sort(key=lambda c: c[:3], reverse=True)
    return [c[3] for c in candidates[:limit]], meta


async def _search_official_web(
    query: str, start: date | None, end: date | None, organization: str | None, region: tuple[str | None, str | None], limit: int
) -> tuple[list[dict], dict]:
    """국토부 외 부처(금융위 등)와 보조 탐색: 네이버 검색 결과 중 정부 공식 도메인만. 요약은 검색 결과 스니펫이며 원문 확인 전이다."""
    web = await naver_search_service.search_web(query, display=100)
    news = await naver_search_service.search_news(query, display=100, sort="sim")
    meta = {"requests": 2, "error": None}
    if not web["ok"] and not news["ok"]:
        meta["error"] = web.get("error")
        return [], meta

    pool = [(raw, None) for raw in (web["items"] if web["ok"] else [])]
    pool += [(raw, _parse_pub_date(raw.get("pubDate"))) for raw in (news["items"] if news["ok"] else [])]

    seen_urls, seen_titles, candidates = set(), set(), []
    for raw, published in pool:
        url = raw.get("originallink") or raw.get("link") or ""
        host = _host(url)
        if not is_official_host(host):
            continue
        org = _org_from_host(host)
        if organization and organization not in org:
            continue
        if published is not None and ((start and published < start) or (end and published > end)):
            continue
        title, desc = _clean(raw.get("title")), _clean(raw.get("description"))
        if url in seen_urls or _title_key(title) in seen_titles:
            continue
        score = _relevance(query, f"{title} {desc}")
        if score < MIN_RELEVANCE:
            continue
        seen_urls.add(url)
        seen_titles.add(_title_key(title))
        item = _policy_item(
            title=title, organization=org, department=None,
            announced_at=published.isoformat() if published else None,
            text=f"{title} {desc}", policy_type=None, summary=desc or None,
            summary_basis="search_snippet_unverified" if desc else None,
            url=url, kind="official_web_search", content_fetched=False, region=region,
        )
        candidates.append((published is not None, score, published or date.min, item))
    candidates.sort(key=lambda c: c[:3], reverse=True)
    return [c[3] for c in candidates[:limit]], meta


def _merge_round_robin(lists: list[list[dict]], limit: int) -> list[dict]:
    """소스별로 정렬된 목록을 번갈아 뽑아 한 소스가 결과를 독점하지 않게 한다. 제목이 같으면 먼저 나온 것만 남긴다."""
    seen, merged = set(), []
    for rank in range(max((len(l) for l in lists), default=0)):
        for l in lists:
            if rank < len(l):
                key = _title_key(l[rank]["title"])
                if key not in seen:
                    seen.add(key)
                    merged.append(l[rank])
    return merged[:limit]


async def search_policy(
    query: str,
    date_from: str | None = None,
    date_to: str | None = None,
    policy_field: str = "주택토지",
    organization: str | None = None,
    max_results: int = POLICY_MAX_RESULTS,
    around_date: str | None = None,
    *,
    complex_address: str | None = None,
) -> dict:
    """정부 공식 정책 자료 검색(언론 기사 제외). 소스:
      1) 국토교통부 보도자료 게시판 - 기간/분야/키워드 검색(긴 기간 가능)
      2) 정책브리핑 정책뉴스 API - 전 부처 기사 본문. 3일 창이라 around_date 또는 30일 이내 기간일 때만 조회
      3) 공식 도메인 웹 검색 - 2)를 쓸 수 없는 경우의 마지막 보조(원문 미확인)
    발표일(announced_at)과 시행일(effective_at)을 구분하고, 확인하지 못한 필드는 null로 둔다."""
    query = _validate_query(query)
    if policy_field not in molit_press_service.SECTION_NAMES:
        raise ToolArgumentError(f"policy_field는 {', '.join(molit_press_service.SECTION_NAMES)} 중 하나여야 합니다.")
    start, end = _resolve_range(date_from, date_to)
    around = parse_date(around_date, end=False) if around_date else None
    explicit_period = start is not None or end is not None
    notes: list[str] = []
    if not explicit_period and around is None:
        end = date.today()
        start = _shift_months(end.replace(day=1), -(POLICY_DEFAULT_MONTHS - 1))
        notes.append(f"기간이 지정되지 않아 최근 {POLICY_DEFAULT_MONTHS}개월({start}~{end})로 검색했습니다.")
    if around is not None and not explicit_period:
        # 특정 시점 확인이 목적이므로 국토부 게시판도 그 전후 ±15일만 본다.
        half = timedelta(days=policy_news_service.MAX_DAYS // 2)
        start, end = around - half, min(around + half, date.today())
    start = start or date(2000, 1, 1)
    end = end or date.today()
    limit = max(1, min(max_results, POLICY_MAX_RESULTS))
    region = policy_text.split_complex_region(complex_address)

    per_source: list[list[dict]] = []
    used_sources: list[str] = []
    errors: list[str] = []
    succeeded = 0  # 오류 없이 응답한 소스 수 - 0건이어도 '정상 응답'이면 성공으로 센다

    molit_scope = organization is None or "국토교통부" in organization
    if molit_scope:
        molit_items, meta = await _search_molit_press(query, start, end, policy_field, region, limit)
        per_source.append(molit_items)
        used_sources.append("국토교통부 보도자료 게시판(molit.go.kr)")
        if meta["error"]:
            errors.append(f"국토교통부 보도자료 조회 실패({meta['error']})")
        else:
            succeeded += 1
        if not meta["error"] and meta["total_for_full_query"] and meta["total_for_full_query"] > 10:
            notes.append(f"국토교통부 보도자료 중 검색어와 일치하는 {meta['total_for_full_query']}건 가운데 최신 10건만 조회했습니다.")

    scan = _news_scan_range(start, end, around, explicit_period)
    news_ok = False
    if scan:
        news_items, meta = await _search_policy_news(query, scan, organization, region, limit)
        used_sources.append(f"정책브리핑 정책뉴스 API({scan[0]}~{scan[1]})")
        if meta["error"]:
            errors.append(f"정책브리핑 정책뉴스 조회 실패({meta['error']})")
        else:
            news_ok = True
            succeeded += 1
            per_source.append(news_items)
            if meta["failed_windows"]:
                notes.append(f"정책뉴스 일부 구간({', '.join(meta['failed_windows'])}) 조회에 실패해 그 기간 기사는 빠졌습니다.")
            notes.append(f"정책브리핑 정책뉴스는 {scan[0]}~{scan[1]}의 기사 {meta['scanned']}건을 받아 검색어·기관으로 거른 결과입니다.")
    elif explicit_period or around is not None or organization is not None:
        notes.append(
            f"정책브리핑 정책뉴스(전 부처 기사 본문)는 {policy_news_service.MAX_DAYS}일 이내 구간에서만 조회됩니다. "
            "가격이 크게 움직인 시점 등 특정 날짜를 around_date로 지정하거나 30일 이내 기간을 지정하면 조회합니다."
        )

    total_so_far = sum(len(l) for l in per_source)
    if not news_ok and (not molit_scope or total_so_far < MIN_MOLIT_RESULTS_BEFORE_FALLBACK):
        web_items, meta = await _search_official_web(query, start, end, organization, region, limit)
        per_source.append(web_items)
        used_sources.append("정부 공식 도메인 웹 검색(보조, 원문 미확인)")
        if meta["error"]:
            errors.append("공식 도메인 웹 검색 실패")
        else:
            succeeded += 1

    # 각 소스 목록은 이미 관련도 순으로 정렬되어 있다(날짜로 다시 정렬하면 가장 관련 있는 항목이 밀린다).
    items = _merge_round_robin(per_source, limit)

    if errors and not items and succeeded == 0:  # 모든 소스가 실패한 경우만 오류. 한 소스만 실패하고 나머지가 0건이면 '없음'
        return {
            "status": "error", "error_type": "source_failed", "notes": notes + errors, "items": [],
            "sources_tried": used_sources,
        }
    notes += errors
    notes += [
        "announced_at은 게시판/기사 게시일(발표일에 해당)이고 effective_at은 제목·요약·본문에 연도까지 명시된 시행일입니다. "
        "effective_at이 null이면 시행일을 확인하지 못한 것이며 implementation_status는 unconfirmed입니다. 발표된 정책이 실제로 시행되었다고 가정하지 마세요.",
        "summary는 공식 페이지/기사에 게시된 요약 원문입니다(summary_basis로 구분). 국토부 보도자료 본문은 첨부파일에 있어 읽지 못했습니다. "
        "summary_basis가 search_snippet_unverified이면 원문 미확인 검색 결과 요약입니다.",
        "region_match는 제목·요약(기사는 본문 앞부분 포함)에 명시된 지역만 근거로 합니다. unknown이면 분석 대상 단지에 적용되는지 확인하지 못한 것입니다.",
    ]
    if not items:
        notes.append("공식 출처에서 조건에 맞는 정책 자료를 찾지 못했습니다. 확인되지 않은 것으로 다뤄야 합니다.")
    return {
        "status": "ok" if items else "no_data",
        "query": query,
        "period": {"from": start.isoformat(), "to": end.isoformat()},
        "around_date": around.isoformat() if around else None,
        "policy_field": policy_field,
        "source_type": "official",
        "sources_tried": used_sources,
        "answer_guide": POLICY_ANSWER_GUIDE,
        "items": items,
        "notes": notes,
    }


# LLM이 임의의 통계 코드를 요청하지 못하도록, 허용하는 지표와 ECOS 코드는 여기서만 관리한다.
# 주의: 코드는 한국은행 ECOS 통계표 기준이며, 인증키가 있는 환경에서 실제 응답으로 한 번 검증해야 한다.
ECONOMIC_INDICATORS: dict[str, dict] = {
    "base_rate": {
        "name": "한국은행 기준금리",
        "stat_code": "722Y001",
        "item_code": "0101000",
        "cycle": "M",
        "unit": "%",
    },
    "mortgage_rate": {
        "name": "예금은행 주택담보대출 금리(신규취급액 기준)",
        "stat_code": "121Y006",
        "item_code": "BECBLA0302",
        "cycle": "M",
        "unit": "%",
    },
}
MAX_ECONOMIC_YEARS = 20


def _ym(d: date) -> str:
    return f"{d.year:04d}{d.month:02d}"


def _shift_months(d: date, months: int) -> date:
    total = d.year * 12 + (d.month - 1) + months
    return date(total // 12, total % 12 + 1, 1)


async def get_economic_data(indicator: str, date_from: str, date_to: str) -> dict:
    spec = ECONOMIC_INDICATORS.get(indicator)
    if spec is None:
        raise ToolArgumentError(f"지원하지 않는 지표입니다: '{indicator}'. 사용 가능: {', '.join(ECONOMIC_INDICATORS)}")
    start, end = parse_date(date_from, end=False), parse_date(date_to, end=True)
    if start > end:
        raise ToolArgumentError(f"date_from({start})이 date_to({end})보다 늦습니다.")
    if end.year - start.year > MAX_ECONOMIC_YEARS:
        raise ToolArgumentError(f"조회 기간은 최대 {MAX_ECONOMIC_YEARS}년까지입니다.")

    # 직전 같은 길이 기간과 비교하기 위해 한 번의 호출로 앞쪽 기간까지 같이 받는다.
    n_months = (end.year - start.year) * 12 + (end.month - start.month) + 1
    prev_start = _shift_months(start, -n_months)
    result = await ecos_service.get_statistic(
        spec["stat_code"], spec["cycle"], _ym(prev_start), _ym(end), spec["item_code"]
    )
    if not result["ok"]:
        return {**_api_failure(result, "한국은행 ECOS"), "indicator": indicator, "name": spec["name"]}

    points = []
    for row in result["rows"]:
        try:
            points.append({"month": f"{row['TIME'][:4]}-{row['TIME'][4:6]}", "value": float(row["DATA_VALUE"])})
        except (KeyError, ValueError, TypeError):
            continue
    points.sort(key=lambda p: p["month"])

    cur_lo, cur_hi = f"{start.year:04d}-{start.month:02d}", f"{end.year:04d}-{end.month:02d}"
    current = [p for p in points if cur_lo <= p["month"] <= cur_hi]
    previous = [p for p in points if p["month"] < cur_lo]

    base = {"indicator": indicator, "name": spec["name"], "unit": spec["unit"], "source": "한국은행 ECOS"}
    if not current:
        return {
            **base,
            "status": "no_data",
            "period": {"from": cur_lo, "to": cur_hi},
            "notes": ["해당 기간의 데이터를 조회하지 못했습니다(미공표 기간이거나 지표가 제공되지 않는 기간)."],
        }

    values = [p["value"] for p in current]
    changes = [
        {"month": b["month"], "from": a["value"], "to": b["value"], "diff_pt": round(b["value"] - a["value"], 2)}
        for a, b in zip(points, points[1:])
        if b["month"] >= cur_lo and b["value"] != a["value"]
    ]
    prev_avg = round(sum(p["value"] for p in previous) / len(previous), 2) if previous else None
    cur_avg = round(sum(values) / len(values), 2)
    notes = []
    if current[-1]["month"] != cur_hi:
        notes.append(f"요청 기간의 마지막 달({cur_hi}) 데이터가 없어 {current[-1]['month']}까지만 반영되었습니다.")
    if not previous:
        notes.append("직전 기간 데이터가 없어 이전 기간과의 비교는 제공하지 못했습니다.")
    return {
        **base,
        "status": "ok",
        "period": {"from": cur_lo, "to": cur_hi},
        "series": current,
        "summary": {
            "start_value": current[0]["value"],
            "end_value": current[-1]["value"],
            "change_pt": round(current[-1]["value"] - current[0]["value"], 2),
            "min": min(values),
            "max": max(values),
            "avg": cur_avg,
        },
        "changes": changes,
        "previous_period": (
            {
                "from": previous[0]["month"],
                "to": previous[-1]["month"],
                "avg": prev_avg,
                "end_value": previous[-1]["value"],
                "avg_diff_pt": round(cur_avg - prev_avg, 2),
            }
            if previous
            else None
        ),
        "notes": notes,
    }
