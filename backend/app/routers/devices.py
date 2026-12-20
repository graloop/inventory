# The devices the boards were salvaged from (Ender 3, a router...). Deleting one
# keeps its boards: they go to "No device".

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Board, Device
from ..schemas import DeviceCreate, DeviceOut, DeviceUpdate

router = APIRouter(prefix="/api/devices", tags=["devices"])


def _get_or_404(db: Session, device_id: int) -> Device:
    device = db.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Device not found.")
    return device


def _out(db: Session, device: Device) -> DeviceOut:
    count = db.scalar(select(func.count()).select_from(Board).where(Board.device_id == device.id))
    return DeviceOut(id=device.id, name=device.name, notes=device.notes, board_count=count)


@router.get("", response_model=list[DeviceOut])
def list_devices(db: Session = Depends(get_db)):
    # One grouped count for all devices, rather than one per device.
    counts = dict(db.execute(select(Board.device_id, func.count()).group_by(Board.device_id)).all())
    devices = db.scalars(select(Device).order_by(func.lower(Device.name), Device.id))
    return [DeviceOut(id=d.id, name=d.name, notes=d.notes, board_count=counts.get(d.id, 0)) for d in devices]


@router.post("", response_model=DeviceOut, status_code=status.HTTP_201_CREATED)
def create_device(body: DeviceCreate, db: Session = Depends(get_db)):
    device = Device(name=body.name, notes=body.notes)
    db.add(device)
    db.commit()
    return _out(db, device)


@router.patch("/{device_id}", response_model=DeviceOut)
def update_device(device_id: int, body: DeviceUpdate, db: Session = Depends(get_db)):
    device = _get_or_404(db, device_id)
    if body.name is not None:
        device.name = body.name
    if "notes" in body.model_fields_set:
        device.notes = body.notes
    db.commit()
    return _out(db, device)


@router.delete("/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_device(device_id: int, db: Session = Depends(get_db)):
    # passive_deletes: the database sets each board's device_id to empty.
    db.delete(_get_or_404(db, device_id))
    db.commit()
