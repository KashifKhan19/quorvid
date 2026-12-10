from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ..db import recipe_store
from ..deps import current_user, ensure_owns, owner_filter
from ..models import Recipe, SaveRecipeRequest

router = APIRouter(prefix="/api/recipes", tags=["recipes"])


@router.get("", response_model=list[Recipe])
async def list_recipes(user: dict = Depends(current_user)):
    return [Recipe(**r) for r in recipe_store.list(user_id=owner_filter(user))]


@router.post("", response_model=Recipe)
async def save_recipe(req: SaveRecipeRequest, user: dict = Depends(current_user)):
    record = recipe_store.create(req.model_dump(mode="json"), user_id=user["id"])
    return Recipe(**record)


@router.delete("/{recipe_id}")
async def delete_recipe(recipe_id: str, user: dict = Depends(current_user)):
    existing = recipe_store.get(recipe_id)
    if existing is None:
        raise HTTPException(404, "recipe not found")
    ensure_owns(existing, user)
    recipe_store.delete(recipe_id)
    return {"deleted": recipe_id}
