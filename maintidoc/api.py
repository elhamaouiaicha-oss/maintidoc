"""API authentifiée. Les décisions explicites ne passent jamais par le LLM."""
from collections import defaultdict, deque
from threading import Lock
import time
from fastapi import FastAPI, HTTPException, Depends, Header, UploadFile, Form
from pydantic import BaseModel, Field

from . import access, db, workflow, mcp_client

limits = defaultdict(deque)
lock = Lock()


async def identity(authorization: str = Header(default="")):
    try:
        if not authorization.startswith("Bearer "):
            raise PermissionError
        user = access.authenticate(authorization[7:])
    except PermissionError:
        raise HTTPException(401, "Clé requise")
    now = time.monotonic()
    with lock:
        calls = limits[user]
        while calls and calls[0] < now - 60:
            calls.popleft()
        if len(calls) >= 30:
            raise HTTPException(429, "Limite atteinte")
        calls.append(now)
    token = access.actor.set(user)
    try:
        yield user
    finally:
        access.actor.reset(token)


app = FastAPI(title="MaintiDoc", dependencies=[Depends(identity)])


class Query(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    doc_id: str | None = None
    agent: bool = True


class Draft(BaseModel):
    equipement: str = Field(min_length=1, max_length=80)
    titre: str = Field(min_length=1, max_length=150)
    description: str = Field(min_length=1, max_length=1800)


class Decision(BaseModel):
    approval_token: str = Field(max_length=180)
    confirmed: bool


def workshop():
    if "atelier" not in access.roles():
        raise HTTPException(403, "Habilitation requise")


def call(name, **kwargs):
    workshop()
    try:
        return mcp_client.call(name, **kwargs)
    except Exception:
        raise HTTPException(409, "Opération refusée ou service indisponible")


@app.get("/documents")
def documents():
    with db.connect() as conn:
        return db.list_documents(conn)


@app.post("/ask", response_model=workflow.Answer)
def ask(req: Query):
    if req.doc_id and req.doc_id not in {d["doc_id"] for d in documents()}:
        raise HTTPException(404, "Document inconnu")
    return workflow.run(req.question, req.doc_id, agent=req.agent)["answer"]


@app.post("/analyze", response_model=workflow.Answer)
def analyze(photo: UploadFile, question: str = Form(max_length=2000)):
    data = photo.file.read(workflow.LIMIT+1)
    try:
        return workflow.run(question, photo=data, agent=False)["answer"]
    except ValueError:
        raise HTTPException(422, "Image ou question invalide")


@app.get("/history/{equipment}")
def history(equipment: str):
    return call("get_equipment_history", equipement=equipment)


@app.get("/tickets/{equipment}")
def tickets(equipment: str):
    return call("get_open_tickets", equipment_id=equipment)


@app.post("/drafts")
def prepare(req: Draft):
    return call("prepare_ticket", **req.model_dump())


@app.get("/drafts/{draft_id}")
def review(draft_id: str):
    ticket = call("get_ticket", ticket_id=draft_id)
    result = {"draft":ticket}
    if ticket["statut"] == "brouillon":
        for action in ("approve","cancel"):
            result[action] = access.issue(action, access.digest(ticket))
    return result


classification_lock = Lock()


@app.post("/drafts/{draft_id}/classification")
def classify(draft_id: str):
    from . import tri
    draft = call("get_ticket", ticket_id=draft_id)
    if draft["statut"] != "brouillon":
        raise HTTPException(409, "Brouillon actif requis")
    if not classification_lock.acquire(blocking=False):
        raise HTTPException(429, "Classement déjà en cours")
    try:
        suggestion = tri.suggerer(draft)
        if not suggestion:
            raise ValueError
        return suggestion
    except Exception:
        raise HTTPException(503, "Avis LoRA indisponible")
    finally:
        classification_lock.release()


@app.post("/drafts/{draft_id}/{action}")
def decide(draft_id: str, action: str, req: Decision):
    if not req.confirmed or action not in ("approve","cancel"):
        raise HTTPException(400, "Décision explicite requise")
    return call("create_ticket" if action=="approve" else "cancel_ticket",
                draft_id=draft_id, approval_token=req.approval_token)
