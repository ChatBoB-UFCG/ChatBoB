from langchain_core.prompts import ChatPromptTemplate
from langgraph.graph import END
import json
from datetime import datetime
from app.core.llm import get_llm
from app.core.prompts import (
    IDENTIFY_MISSING_FIELDS_PROMPT,
    STARTER_PROMPT,
    EXTRACT_FROM_MESSAGE_PROMPT,
    GENERATE_QUESTION_PROMPT,
)

llm = get_llm()


def _is_empty(value):
    return value is None or value == "" or value == [] or value == {}


def _missing_required(schema_fields, extracted):
    return [
        name
        for name, spec in schema_fields.items()
        if isinstance(spec, dict) and spec.get("required") and _is_empty(extracted.get(name))
    ]

def starter_node(state):
    template = ChatPromptTemplate.from_template(STARTER_PROMPT)
    chain = template | llm

    state["logs"].append("STARTER: Iniciando classificação de intenção...")

    intent = chain.invoke({
            "context_messages": state.get("context_messages"),
            "last_asked_question": state.get("last_asked_question"),
            "last_user_message": state.get("last_user_message"),
            "schema": state["schema"].fields
    }
    ).content.strip().upper()

    state["logs"].append(f"STARTER: Intenção classificada como {intent}")


    if 'EXTRACT' in intent:
        return {"next": "extractor", "logs": state["logs"]}
    return {"next": "ask", "logs": state["logs"]}

def extractor_node(state):

    state['logs'].append("EXTRACTOR: extraindo informações...")
    template = ChatPromptTemplate.from_template(EXTRACT_FROM_MESSAGE_PROMPT)

    chain = template | llm

    resp = chain.invoke({
        "schema": state["schema"].fields,
        "context_messages" : state.get("context_messages"),
        "last_user_message": state["last_user_message"],
        "last_asked_question": state["last_asked_question"],
        "extracted": state["extracted"]
        }
    ).content.strip()

    try:
        partial = json.loads(resp)
    except Exception:
        partial = {}
        state['logs'].append("EXTRACTOR: falha ao parsear JSON, extraído vazio.")

    if not isinstance(partial, dict):
        state['logs'].append(
            f"EXTRACTOR: resposta não era um objeto JSON ({type(partial).__name__}), extraído vazio."
        )
        partial = {}

    extracted = state["extracted"]
    extracted.update(partial)

    state['logs'].append(f"EXTRACTOR: extraído {partial}")
    return {"extracted": extracted, "next": "missing", "logs": state["logs"]}

def missing_node(state):
    state["logs"].append("MISSING: verificando campos faltantes via LLM...")
    
    template = ChatPromptTemplate.from_template(IDENTIFY_MISSING_FIELDS_PROMPT)
    chain = template | llm

    resp = chain.invoke({ 
        "schema": state["schema"].fields,
        "extracted": state["extracted"],
        "context_messages": state.get("context_messages")
    }).content.strip()


    try:
        parsed = json.loads(resp)
        missing = parsed.get("missing", [])
    except Exception:
        schema_fields = state["schema"].fields
        extracted = state.get("extracted", {})
        missing = [field for field in schema_fields if field not in extracted or not extracted[field]]
        state["logs"].append("MISSING: falha ao parsear JSON, usando lógica fallback.")

    added = [
        field
        for field in _missing_required(state["schema"].fields, state.get("extracted", {}))
        if field not in missing
    ]
    if added:
        missing = list(missing) + added
        state["logs"].append(f"MISSING: obrigatórios sem valor acrescentados: {added}")

    state["logs"].append(f"MISSING: campos faltantes identificados: {missing}")

    out = {"missing_fields": missing, "logs": state["logs"]}
    out["next"] = "ask" if missing else "output"
    return out

def ask_node(state):

    state["logs"].append("ASK: gerando pergunta para campo faltante...")
    missing = state.get("missing_fields", [])

    if not missing:
        state["logs"].append("ASK: campo vazio")

    template = ChatPromptTemplate.from_template(GENERATE_QUESTION_PROMPT)
    chain = template | llm

    raw = chain.invoke({
        "context_messages": state["context_messages"],
        "extracted": state["extracted"],
        "missing_fields": missing,
        "schema": state["schema"].fields,
        "last_asked_question": state["last_asked_question"],
        "last_user_message": state["last_user_message"]
    }).content.strip()

    state["context_messages"].append({
        "role": "assistant",
        "content": raw
    })

    state["logs"].append(f"ASK: pergunta gerada: {raw}")

    return {
        "question_to_ask": raw,
        "last_asked_question": raw,
        "context_messages": state["context_messages"],
        "next": None,
        "logs": state["logs"]
        }

def output_node(state):
    current_time_str = datetime.now().isoformat()
    state["logs"].append(f"OUTPUT: gerando JSON final com timestamp {current_time_str}...")

    schema_fields = state["schema"].fields
    extracted = state.get("extracted", {})
    final_json = {
        "metadata": {
            "created_at": current_time_str,
            "source": "ChatBoB",
            "schema_version": "1.0",
        },
        "data": {name: extracted.get(name) for name in schema_fields},
        "missing_fields": _missing_required(schema_fields, extracted),
    }

    state["logs"].append(
        f"OUTPUT: JSON final gerado: {json.dumps(final_json, ensure_ascii=False, indent=2)}"
    )

    return {"final_json": final_json, "status_finished": True, "logs": state["logs"], "next": END}
