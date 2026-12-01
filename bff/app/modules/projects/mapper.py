from google.protobuf import json_format

from proto import projects_pb2 as pb

SOURCES = ("austin", "dallas", "texas")


def create_to_json(request, hardware_field="capacity"):
    hardware_list = []

    for item in request.hardware_list:
        quantity = item.allocation
        hardware_list.append({
            "hardwareId": item.hardware_id,
            "allocation": quantity,
            "capacity": quantity,
        })

    return {
        "creatorId": request.creator_id,
        "projectId": request.project_id,
        "projectName": request.project_name,
        "projectDesc": request.project_desc,
        "orgId": request.org_id,
        "budget": request.budget,
        "hardwareList": hardware_list,
    }


def membership_to_json(request):
    data = {
        "projectId": request.project_id,
        "orgId": request.org_id,
        "userId": request.user_id,
    }
    if request.HasField("user_name") and request.user_name.strip():
        data["userName"] = request.user_name
    return data


def delete_to_json(request):
    return {
        "projectId": request.project_id,
        "orgId": request.org_id,
        "userId": request.user_id,
    }


def search_to_json(request):
    result = {}
    for field, key in (("org_id", "orgId"), ("project_id", "projectId"), ("user_id", "userId")):
        # Blank filters are ignored, as the contract says.
        if request.HasField(field) and getattr(request, field).strip():
            result[key] = getattr(request, field)
    return result


def summary_to_proto(data):
    return pb.ProjectSummary(
        project_id=data["projectId"],
        project_name=data["projectName"],
        org_id=data["orgId"],
        joined_users=data.get("joined_users") or data.get("joinedUsers") or [],
    )


def project_to_proto(data):
    return pb.Project(
        project_id=data["projectId"],
        project_name=data["projectName"],
        project_desc=data.get("projectDesc") or "",
        creator_id=data.get("creatorId", ""),
        org_id=data["orgId"],
        budget=data.get("budget", 0),
        hardware_list=[
            pb.HardwareItem(
                hardware_id=item["hardwareId"],
                allocation=item.get("allocation", item.get("capacity", 0)),
            )
            for item in data.get("hardwareList", [])
        ],
        joined_users=data.get("joined_users") or data.get("joinedUsers") or [],
    )


def budget_context_to_json(request):
    return {
        "orgId": request.org_id,
        "budget": request.budget,
        "items": [
            {"description": item.description, "quantity": item.quantity}
            for item in request.items
        ],
    }


# ---------------------------------------------------------------- price answers
#
# The gRPC upstream already answers in the contract's shape. The REST API (v1.4) writes
# "not available" instead of an object and may send null; both mean "no data".


def _source(value):
    if isinstance(value, dict):
        if "available" in value:
            return value
        return {"available": True, "stats": value}
    return {"available": False}


def _with_sources(data):
    data = dict(data)
    for source in SOURCES:
        data[source] = _source(data.get(source))
    return data


def _parse(data, message):
    return json_format.ParseDict(data, message, ignore_unknown_fields=True)


def unit_price_to_proto(data):
    return _parse(_with_sources(data), pb.GetUnitPriceResponse())


def department_spend_to_proto(data):
    return _parse(_with_sources(data), pb.GetDepartmentSpendResponse())


def _estimate(item):
    item = dict(item)
    if not isinstance(item.get("unitPrice"), dict):
        item.pop("unitPrice", None)
        item.pop("estimatedCost", None)
        item["priced"] = False
    elif "priced" not in item:
        item["priced"] = True
    if not isinstance(item.get("estimatedCost"), dict):
        item.pop("estimatedCost", None)
    return item


def budget_context_to_proto(data):
    data = dict(data)
    data["items"] = [_estimate(item) for item in data.get("items") or []]
    if not isinstance(data.get("totalEstimate"), dict):
        data.pop("totalEstimate", None)
    if not isinstance(data.get("withinBudget"), bool):
        data.pop("withinBudget", None)
    if not isinstance(data.get("unpricedItems"), int):
        data["unpricedItems"] = sum(1 for item in data["items"] if not item["priced"])
    return _parse(data, pb.GetBudgetContextResponse())
