"""Example feature: items CRUD plus one LLM call. Copy this folder to start a new feature."""

import openai
from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.config import AppSettings
from app.db import DB
from app.items.models import Item
from app.items.schemas import ItemIn, ItemOut
from app.llm import LLM

router = APIRouter(prefix="/items", tags=["items"])


def find(db: DB, item_id: int) -> Item:
    item = db.get(Item, item_id)
    if item is None:
        raise HTTPException(404, "Item not found.")
    return item


@router.get("", response_model=list[ItemOut])
def list_items(db: DB):
    return db.scalars(select(Item).order_by(Item.id.desc())).all()


@router.post("", response_model=ItemOut, status_code=201)
def create_item(payload: ItemIn, db: DB):
    item = Item(**payload.model_dump())
    db.add(item)
    db.commit()
    return item


@router.get("/{item_id}", response_model=ItemOut)
def get_item(item_id: int, db: DB):
    return find(db, item_id)


@router.delete("/{item_id}", status_code=204)
def delete_item(item_id: int, db: DB):
    db.delete(find(db, item_id))
    db.commit()


@router.post("/{item_id}/summarize", response_model=ItemOut)
async def summarize_item(item_id: int, db: DB, llm: LLM, settings: AppSettings):
    item = find(db, item_id)
    try:
        response = await llm.chat.completions.create(
            model=settings.openai_model,
            messages=[
                {"role": "system", "content": "Summarize the user's text in one sentence."},
                {"role": "user", "content": item.body},
            ],
        )
    except openai.APIError as exc:
        # Upstream error bodies can echo prompts or account details; keep them out of responses.
        raise HTTPException(502, "The LLM request failed.") from exc
    summary = response.choices[0].message.content
    if not summary:
        raise HTTPException(502, "The LLM returned no text.")
    item.summary = summary.strip()
    db.commit()
    return item
