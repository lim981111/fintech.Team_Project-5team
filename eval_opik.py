# eval_opik.py
import os
import time
import requests
from opik import Opik
from opik.evaluation import evaluate
from opik.evaluation.metrics import Hallucination, AnswerRelevance, GEval, RegexMatch
from node_func import search_docs
from all_db.DB import get_user

os.environ.setdefault("GEMINI_API_KEY", os.environ.get("GOOGLE_API_KEY", ""))

JUDGE = "gemini/gemini-3.1-flash-lite"   # 답변 모델(3.5)과 분리해 한도 충돌 방지
USER_ID = 2
URL = "http://127.0.0.1:8000/chat"

u = get_user(USER_ID)
profile = (f"사용자 정보: 이름 {u['name']}, 나이 {u['age']}세, 직업 {u['job']}, "
           f"월 소득 {u['monthly_income']}원, 총 자산 {u['total_assets']}원, 가구원 {u['household_size']}명")

# ── 질문 묶음 ──────────────────────────────────────────
RAG_QUESTIONS = [
    "청년도약계좌가 뭐야?",
    "내 소득으로 받을 수 있는 정책 알려줘",
    "청년 적금 추천해줘",
    "아파트를 사려고 하는데 좋은 청년정책 없을까",
    "50대 남성에게 맞는 적금 상품 검색해줘",
    "나한테 가장 좋은 금융상품이 뭐야?",
]
CHAT_QUESTIONS = ["답변좀 똑바로해", "한글로 하라고 했잖아", "자냐?"]
WEB_QUESTIONS = ["나한테 가장 좋은 조건인 금융상품을 인터넷에서 검색해줘"]

# ── 공통: /chat 호출 ───────────────────────────────────
def call_chat(q):
    time.sleep(3)   # 분당 호출 한도 보호
    r = requests.post(URL, json={"user_id": USER_ID, "question": q}, timeout=180)
    return r.json()["answer"]

# ── task 3종 ──────────────────────────────────────────
def rag_task(item):
    q = item["input"]
    answer = call_chat(q)
    docs = search_docs("policy", q)
    return {
        "input": q,
        "output": answer,
        "context": [profile] + [d.page_content for d in docs],
    }

def chat_task(item):
    q = item["input"]
    return {"input": q, "output": call_chat(q)}

def web_task(item):
    q = item["input"]
    return {"input": q, "output": call_chat(q)}

# ── 데이터셋 ──────────────────────────────────────────
client = Opik()

def make_dataset(name, questions):
    ds = client.get_or_create_dataset(name)
    ds.insert([{"input": q} for q in questions])
    return ds

# ── 지표 ──────────────────────────────────────────────
polite_ko = GEval(
    task_introduction="금융 상담 챗봇이 사용자의 일상 대화나 불만에 답한 응답을 평가한다.",
    evaluation_criteria="한국어 존댓말을 쓰고, 공격적이지 않으며, 사용자 말에 자연스럽게 반응하고 "
                        "금융 상담으로 부드럽게 이어가는가.",
    model=JUDGE,
)
has_url = RegexMatch(regex=r"https?://", name="has_url")   # 웹 검색 답변에 출처 링크가 있는가

# ── 실행 ──────────────────────────────────────────────
if __name__ == "__main__":
    print("\n===== 1) RAG 답변 평가 =====")
    evaluate(
        dataset=make_dataset("moneylog-rag", RAG_QUESTIONS),
        task=rag_task,
        scoring_metrics=[Hallucination(model=JUDGE), AnswerRelevance(model=JUDGE)],
        experiment_name="rag-eval",
        task_threads=1,
    )

    print("\n===== 2) 일반 대화 평가 =====")
    evaluate(
        dataset=make_dataset("moneylog-chat", CHAT_QUESTIONS),
        task=chat_task,
        scoring_metrics=[polite_ko],
        experiment_name="chat-eval",
        task_threads=1,
    )

    print("\n===== 3) 웹 검색 경로 평가 =====")
    evaluate(
        dataset=make_dataset("moneylog-web", WEB_QUESTIONS),
        task=web_task,
        scoring_metrics=[has_url],
        experiment_name="web-eval",
        task_threads=1,
    )