# The supplies (screws, inserts, wire...): counted or just "few / some / lots".
# A supply with no spec is unread: it only has photos Claude hasn't read yet.

from fastapi import APIRouter, Depends, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .. import storage
from ..database import get_db
from ..models import Bag, Supply
from ..schemas import FileResult, SupplyCreate, SupplyOut, SupplyUpdate
from .photos import add_photos, nothing_added

router = APIRouter(prefix="/api/supplies", tags=["supplies"])


def _get_or_404(db: Session, supply_id: int) -> Supply:
    supply = db.get(Supply, supply_id)
    if supply is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Supply not found.")
    return supply


def _check(db: Session, spec: str | None, qty: int | None, amount: str | None, bag_id: int | None) -> None:
    if spec and qty is None and amount is None:
        raise HTTPException(422, "A supply needs a count or an amount.")
    if bag_id is not None and db.get(Bag, bag_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bag not found.")


def _count_or_amount(changes: dict) -> None:
    """Counted or by amount, never both: setting one clears the other."""
    if changes.get("qty") is not None and changes.get("amount") is not None:
        raise HTTPException(422, "Give a count or an amount, not both.")
    if changes.get("amount") is not None:
        changes.setdefault("qty", None)
    elif changes.get("qty") is not None:
        changes.setdefault("amount", None)


@router.get("", response_model=list[SupplyOut])
def list_supplies(kind: str | None = None, unread: bool = False, db: Session = Depends(get_db)):
    query = select(Supply).options(selectinload(Supply.photos)).order_by(Supply.id)
    if kind is not None:
        query = query.where(Supply.kind == kind)
    if unread:
        query = query.where(Supply.spec.is_(None))
    return list(db.scalars(query))


@router.get("/{supply_id}", response_model=SupplyOut)
def get_supply(supply_id: int, db: Session = Depends(get_db)):
    return _get_or_404(db, supply_id)


@router.post("", response_model=SupplyOut, status_code=status.HTTP_201_CREATED)
def create_supply(body: SupplyCreate, db: Session = Depends(get_db)):
    _check(db, body.spec, body.qty, body.amount, body.bag_id)
    changes = body.model_dump()
    _count_or_amount(changes)
    supply = Supply(**changes)
    db.add(supply)
    db.commit()
    return supply


@router.patch("/{supply_id}", response_model=SupplyOut)
def update_supply(supply_id: int, body: SupplyUpdate, db: Session = Depends(get_db)):
    supply = _get_or_404(db, supply_id)
    changes = body.model_dump(exclude_unset=True)
    # null means "keep it" for kind and needs_review; the rest can be cleared.
    for field in ("kind", "needs_review"):
        if changes.get(field, 0) is None:
            del changes[field]
    if "spec" in changes and changes["spec"] is None and supply.spec:
        # An empty spec would make it "unread" again: gone from the search and the connector.
        raise HTTPException(422, "A supply needs a spec.")
    _count_or_amount(changes)
    after = {f: changes.get(f, getattr(supply, f)) for f in ("spec", "qty", "amount", "bag_id")}
    _check(db, **after)
    changes.setdefault("needs_review", False)  # saved by hand: it has been looked at
    for field, value in changes.items():
        setattr(supply, field, value)
    db.commit()
    return supply


@router.delete("/{supply_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_supply(supply_id: int, db: Session = Depends(get_db)):
    supply = _get_or_404(db, supply_id)
    names = [p.file_name for p in supply.photos]  # the rows go with the supply, the files don't
    db.delete(supply)
    db.commit()
    for name in names:  # files only once the rows are really gone
        storage.delete_file(name)


@router.post("/{supply_id}/photos", response_model=list[FileResult])
def add_supply_photos(supply_id: int, files: list[UploadFile], new: bool = False, db: Session = Depends(get_db)):
    """`new`: the Add screen made this supply a moment ago, to hold these photos."""
    supply = _get_or_404(db, supply_id)
    results = add_photos(db, files, supply=supply)
    if new and supply.unread and not supply.photos:
        # Like a board with only photos: with none added, there is nothing in it to read.
        db.delete(supply)
        db.commit()
        return nothing_added(results)
    return results
