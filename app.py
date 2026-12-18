"""Simple Agentic AI app - SNA Assignment (Sarmad Magsi, 2K23/IT/141).

An agent receives a user instruction, decides which tool(s) to call
(get_system_info, calculate, get_time, word_count), runs them and stores
the whole execution history in a database (MySQL/PostgreSQL via
DATABASE_URL, SQLite fallback for local testing).

LLM: if ANTHROPIC_API_KEY is set, Claude is used for tool selection.
Otherwise a built-in rule-based planner is used so the demo still works.
Secrets are read ONLY from environment variables (.env, never committed).
"""
import json
import os
import platform
import re
import shutil
import time
from datetime import datetime

from flask import Flask, jsonify, render_template, request
from sqlalchemy import Column, DateTime, Integer, String, Text, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

app = Flask(__name__)

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///agent_history.db")
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
Base = declarative_base()
Session = sessionmaker(bind=engine)


class Run(Base):
    __tablename__ = "agent_runs"
    id = Column(Integer, primary_key=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    instruction = Column(Text, nullable=False)
    tools_used = Column(String(255))
    result = Column(Text)


Base.metadata.create_all(engine)


# ----------------------------- TOOLS ---------------------------------
def get_system_info(_: str = "") -> str:
    total, used, free = shutil.disk_usage("/")
    load = os.getloadavg()[0] if hasattr(os, "getloadavg") else 0
    return (f"Host={platform.node()} OS={platform.system()} {platform.release()} "
            f"Python={platform.python_version()} Disk free={free // 2**30}GB "
            f"Load1m={load:.2f}")


def calculate(expr: str) -> str:
    if not re.fullmatch(r"[0-9+\-*/().% ]+", expr or ""):
        return "Invalid expression"
    try:
        return str(eval(expr, {"__builtins__": {}}, {}))  # chars whitelisted above
    except Exception as e:
        return f"Error: {e}"


def get_time(_: str = "") -> str:
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")


def word_count(text: str) -> str:
    return f"{len(text.split())} words, {len(text)} characters"


TOOLS = {
    "get_system_info": get_system_info,
    "calculate": calculate,
    "get_time": get_time,
    "word_count": word_count,
}


# ----------------------------- AGENT ---------------------------------
def plan_rule_based(instruction: str):
    """Fallback planner: returns list of (tool, argument)."""
    low = instruction.lower()
    plan = []
    if any(k in low for k in ("system", "server", "disk", "os ", "info")):
        plan.append(("get_system_info", ""))
    if any(k in low for k in ("time", "date", "today")):
        plan.append(("get_time", ""))
    m = re.search(r"(\d[\d+\-*/().% ]*\d)", instruction)
    if m and any(op in m.group(1) for op in "+-*/%"):
        plan.append(("calculate", m.group(1)))
    if "count" in low or "words" in low:
        text = instruction.split(":", 1)[-1]
        plan.append(("word_count", text.strip()))
    return plan


def plan_with_llm(instruction: str):
    import anthropic  # imported lazily
    client = anthropic.Anthropic()  # key from ANTHROPIC_API_KEY env var
    prompt = (
        "You are a planner for an agent. Tools: get_system_info(), get_time(), "
        "calculate(expr), word_count(text). Reply ONLY with JSON list like "
        '[{"tool":"calculate","arg":"2+2"}].\nInstruction: ' + instruction
    )
    msg = client.messages.create(
        model=os.environ.get("LLM_MODEL", "claude-haiku-4-5"),
        max_tokens=300,
        messages=[{"role": "user", "content": prompt}],
    )
    data = json.loads(re.search(r"\[.*\]", msg.content[0].text, re.S).group(0))
    return [(d["tool"], d.get("arg", "")) for d in data if d["tool"] in TOOLS]


def run_agent(instruction: str):
    mode = "rule-based"
    plan = []
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            plan, mode = plan_with_llm(instruction), "llm"
        except Exception:
            plan = []
    if not plan:
        plan = plan_rule_based(instruction)
    steps = [{"tool": t, "arg": a, "output": TOOLS[t](a)} for t, a in plan]
    return mode, steps


# ----------------------------- ROUTES --------------------------------
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/health")
def health():
    return jsonify(status="ok")


@app.route("/api/agent", methods=["POST"])
def agent_endpoint():
    instruction = (request.get_json(silent=True) or {}).get("instruction", "").strip()
    if not instruction:
        return jsonify(error="instruction required"), 400
    mode, steps = run_agent(instruction)
    summary = "; ".join(f"{s['tool']} -> {s['output']}" for s in steps) or "No tool matched."
    with Session() as s:
        s.add(Run(instruction=instruction,
                  tools_used=",".join(x["tool"] for x in steps), result=summary))
        s.commit()
    return jsonify(mode=mode, steps=steps, summary=summary)


@app.route("/api/history")
def history():
    with Session() as s:
        rows = s.query(Run).order_by(Run.id.desc()).limit(20).all()
        return jsonify([{"id": r.id, "time": r.created_at.isoformat(),
                         "instruction": r.instruction, "tools": r.tools_used,
                         "result": r.result} for r in rows])


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 8000)))
