"""Website views built from several hardware.v1 calls.

These used to be BFF-only RPCs (CheckIn, GetProjectHardware, GetUserHardware). The BFF now
serves the Hardware team's contract as is, so the HTTP layer composes them here, over the
BFF's own loopback HardwareService.
"""

import asyncio
from dataclasses import dataclass

import grpc

from proto import hardware_pb2 as pb

PAGE_SIZE = 100
MAX_PAGES = 50
TIMEOUT = 30


class NotEnoughHeld(Exception):
    def __init__(self, held):
        super().__init__(f"This project only holds {held} of that hardware")
        self.held = held


@dataclass
class ProjectHardware:
    hardware_id: str
    name: str
    category: str
    reserved: int
    out: int


@dataclass
class UserHardware:
    hardware_id: str
    name: str
    category: str
    quantity: int
    outstanding: int


async def all_pages(method, request_type, **fields):
    items = []
    for page in range(1, MAX_PAGES + 1):
        result = await method(request_type(page=page, size=PAGE_SIZE, **fields), timeout=TIMEOUT)
        items.extend(result.items)
        if not result.items or len(items) >= result.total:
            break
    return items


async def get_many(stub, hardware_ids):
    """Hardware records by id; unknown ids are left out."""
    unique = list(dict.fromkeys(hardware_ids))
    results = await asyncio.gather(
        *[
            stub.GetHardware(pb.GetHardwareRequest(hardware_id=hardware_id), timeout=TIMEOUT)
            for hardware_id in unique
        ],
        return_exceptions=True,
    )
    found = {}
    for hardware_id, result in zip(unique, results):
        if isinstance(result, grpc.aio.AioRpcError) and result.code() == grpc.StatusCode.NOT_FOUND:
            continue
        if isinstance(result, BaseException):
            raise result
        found[hardware_id] = result
    return found


def _name(hardware, hardware_id):
    item = hardware.get(hardware_id)
    return item.name if item is not None and item.name else hardware_id


def _category(hardware, hardware_id):
    item = hardware.get(hardware_id)
    return item.category if item is not None else ""


async def project_hardware(stub, project_id):
    allocations = await all_pages(
        stub.ListAllocations, pb.ListAllocationsRequest, project_id=project_id
    )
    hardware = await get_many(stub, [a.hardware_id for a in allocations])
    return {
        a.hardware_id: ProjectHardware(
            hardware_id=a.hardware_id,
            name=_name(hardware, a.hardware_id),
            category=_category(hardware, a.hardware_id),
            reserved=a.quantity,
            out=a.out,
        )
        for a in allocations
    }


async def user_hardware(stub, user_id):
    checkouts = await all_pages(
        stub.ListCheckouts, pb.ListCheckoutsRequest, user_id=user_id, outstanding=False
    )
    totals = {}
    for checkout in checkouts:
        quantity, outstanding = totals.get(checkout.hardware_id, (0, 0))
        totals[checkout.hardware_id] = (
            quantity + checkout.quantity,
            outstanding + checkout.outstanding,
        )
    hardware = await get_many(stub, list(totals))
    return [
        UserHardware(
            hardware_id=hardware_id,
            name=_name(hardware, hardware_id),
            category=_category(hardware, hardware_id),
            quantity=quantity,
            outstanding=outstanding,
        )
        for hardware_id, (quantity, outstanding) in totals.items()
    ]


async def check_in(stub, project_id, hardware_id, quantity, reason, request_id):
    """Return `quantity` units, spread over the project's open checkouts (oldest first)."""
    checkouts = await all_pages(
        stub.ListCheckouts,
        pb.ListCheckoutsRequest,
        project_id=project_id,
        hardware_id=hardware_id,
        outstanding=True,
    )
    held = sum(checkout.outstanding for checkout in checkouts)
    if quantity > held:
        raise NotEnoughHeld(held)

    remaining = quantity
    for checkout in checkouts:
        if remaining == 0:
            break
        part = min(remaining, checkout.outstanding)
        if part <= 0:
            continue
        await stub.ReturnCheckout(
            pb.ReturnCheckoutRequest(
                checkout_id=checkout.id,
                quantity=part,
                reason=reason,
                request_id=f"{request_id}.{checkout.id}",
            ),
            timeout=TIMEOUT,
        )
        remaining -= part
