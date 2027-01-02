"""Pause LangGraph. Le fichier des brouillons reste la source durable."""
from functools import lru_cache
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command, interrupt
from . import access


class Review(TypedDict, total=False):
    digest: str
    decision: str


def review(state):
    reply = interrupt({"digest":state["digest"]})
    if reply["digest"] != state["digest"] or reply["action"] not in ("approve","cancel"):
        raise PermissionError("Décision incompatible")
    return {"decision":reply["action"]}


@lru_cache(maxsize=128)
def pending(identifier, digest):
    graph = StateGraph(Review)
    graph.add_node("review",review)
    graph.add_edge(START,"review")
    graph.add_edge("review",END)
    app = graph.compile(checkpointer=InMemorySaver())
    cfg = {"configurable":{"thread_id":identifier}}
    result = app.invoke({"digest":digest},cfg)
    if not result.get("__interrupt__"):
        raise RuntimeError("Pause absente")
    return app,cfg


def resume(ticket, action):
    # Appelé sous verrou après contrôle de la signature et de l'identité.
    digest = access.digest(ticket)
    app,cfg = pending(ticket["id"],digest)
    if not app.get_state(cfg).next:
        pending.cache_clear()
        app,cfg = pending(ticket["id"],digest)
    result = app.invoke(Command(resume={"action":action,"digest":digest}),cfg)
    if result.get("decision") != action:
        raise PermissionError("Décision absente")
