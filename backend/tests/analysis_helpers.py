"""분석 기능 테스트 공용 헬퍼: 거래 데이터 생성 + 스크립트된 가짜 LLM."""

from langchain_core.messages import AIMessage

from app.analysis.agent import Claim, FinalAnswer
from app.db.models import RentTransaction, SaleTransaction
from tests.conftest import make_apartment


async def add_sale(db, complex_id, y, m, d, amount, *, area=84.97, floor=5, cdeal=None):
    apartment = await make_apartment(db, complex_id=complex_id)
    db.add(
        SaleTransaction(
            apartment_id=apartment.id, sgg_cd="11680", exclu_use_ar=area,
            floor=floor, deal_year=y, deal_month=m, deal_day=d, deal_amount=amount, cdeal_type=cdeal,
        )
    )
    await db.flush()


async def add_rent(db, complex_id, y, m, d, deposit, *, rent=0, area=84.97, floor=5, seq="S1"):
    # apt_seq는 건물을 식별하므로, 같은 seq라도 단지가 다르면 다른 건물이 되도록 단지 id를 붙인다.
    apartment = await make_apartment(db, complex_id=complex_id, apt_seq=f"{complex_id}:{seq}")
    db.add(
        RentTransaction(
            apartment_id=apartment.id, sgg_cd="11680",
            exclu_use_ar=area, floor=floor, deal_year=y, deal_month=m, deal_day=d, deposit=deposit, monthly_rent=rent,
        )
    )
    await db.flush()


def call(name, args, call_id="c1"):
    return {"name": name, "args": args, "id": call_id, "type": "tool_call"}


def final_answer(**overrides) -> FinalAnswer:
    base = dict(
        summary="요약", detail="세부", confirmed_facts=[], possible_causes=[], unverified=[], clarification_question=None, verdict=None
    )
    base.update(overrides)
    return FinalAnswer(**base)


class FakeLLM:
    """rounds: LLM이 차례로 돌려줄 tool_calls 목록(없으면 Tool 호출 없이 종료). final: 최종 구조화 답변.
    finals: 최종 답변을 호출 순서대로 따로 지정(수치 재작성처럼 같은 질문에 답이 바뀌는 경우). 마지막 값은 이후 호출에도 반복한다."""

    def __init__(self, rounds, final=None, *, fail_with: Exception | None = None, finals=None):
        self.rounds = list(rounds)
        self.final = final or final_answer()
        self.finals = list(finals or [])
        self.fail_with = fail_with
        self.tool_llm_calls = 0
        self.final_calls = 0
        self.seen_messages: list = []
        self.all_final_messages: list = []
        self._n = 0

    def bind_tools(self, tools):
        outer = self

        class Bound:
            async def ainvoke(self, messages):
                if outer.fail_with:
                    raise outer.fail_with
                outer.tool_llm_calls += 1
                outer.seen_messages.append(messages)
                if not outer.rounds:
                    return AIMessage(content="더 이상 호출 없음")
                calls = outer.rounds.pop(0)
                return AIMessage(content="", tool_calls=calls)

        return Bound()

    def with_structured_output(self, schema):
        outer = self

        class Structured:
            async def ainvoke(self, messages):
                if outer.fail_with:
                    raise outer.fail_with
                outer.final_calls += 1
                outer.final_messages = messages
                outer.all_final_messages.append(messages)
                if outer.finals:
                    return outer.finals.pop(0) if len(outer.finals) > 1 else outer.finals[0]
                return outer.final

        return Structured()


def molit_row(pid, title, date_="2025-10-30", field="주택토지"):
    return {"id": pid, "title": title, "field": field, "date": date_, "url": f"https://www.molit.go.kr/USR/NEWS/m_71/dtl.jsp?id={pid}"}


def molit_detail(*points, dept="주택정책과", registered="2025-10-30 11:00"):
    return {"ok": True, "title": None, "summary_points": list(points), "department": dept, "registered_at": registered, "attachments": []}


def patch_molit(monkeypatch, *, lists=None, details=None, list_error=None):
    """국토부 보도자료 게시판 호출을 가짜로 바꾼다. lists: {검색어(None=전체): [row,...]}, details: {id: detail dict | None(실패)}."""
    from app.analysis import external_tools

    state = {"list_calls": [], "detail_calls": [], "sessions": 0}

    class FakeSession:
        requests = 0

        async def __aenter__(self):
            state["sessions"] += 1
            return self

        async def __aexit__(self, *exc):
            return False

        async def search_list(self, keyword, start, end, section=None):
            state["list_calls"].append({"keyword": keyword, "start": start, "end": end, "section": section})
            if list_error:
                return {"ok": False, "error": list_error}
            rows = (lists or {}).get(keyword, (lists or {}).get("*", []))
            return {"ok": True, "total": len(rows), "items": rows}

        async def fetch_detail(self, press_id):
            state["detail_calls"].append(press_id)
            d = (details or {}).get(press_id)
            return d if d else {"ok": False, "error": "http_error"}

    monkeypatch.setattr(external_tools.molit_press_service, "MolitSession", FakeSession)
    return state


__all__ = ["add_sale", "add_rent", "call", "final_answer", "FakeLLM", "Claim", "molit_row", "molit_detail", "patch_molit"]
