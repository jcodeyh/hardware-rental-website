import grpc
import pytest
import pytest_asyncio

from app.modules.projects.grpc_client import ProjectsGrpcClient
from app.modules.projects.grpc_service import ProjectsService
from proto import projects_pb2 as pb
from proto import projects_pb2_grpc as pb_grpc


class RecordingProjects:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        if name == "hardware_item_field":
            raise AttributeError(name)

        async def call(*args, **kwargs):
            self.calls.append(name)
            return {"success": True, "projectList": [], "answer": name}
        return call


@pytest_asyncio.fixture
async def service():
    projects = RecordingProjects()
    server = grpc.aio.server()
    pb_grpc.add_ProjectsServiceServicer_to_server(ProjectsService(projects), server)
    port = server.add_insecure_port("127.0.0.1:0")
    await server.start()
    channel = grpc.aio.insecure_channel(f"127.0.0.1:{port}")
    try:
        yield projects, pb_grpc.ProjectsServiceStub(channel)
    finally:
        await channel.close()
        await server.stop(grace=0)


def _create(**changes):
    fields = {
        "creator_id": "u_alice", "project_id": "P001", "project_name": "Office", "project_desc": "Lab",
        "org_id": "AUS", "budget": 10,
    }
    fields.update(changes)
    return pb.CreateProjectRequest(**fields)


INVALID_REQUESTS = [
    ("CreateProject", _create(creator_id=" ")),
    ("CreateProject", _create(project_id="")),
    ("CreateProject", _create(project_name="")),
    ("CreateProject", _create(project_desc="  ")),
    ("DeleteProject", pb.DeleteProjectRequest(org_id="AUS", project_id="P001")),
    ("CreateProject", _create(org_id="")),
    ("CreateProject", _create(budget=-1)),
    ("CreateProject", _create(hardware_list=[pb.HardwareItem(hardware_id="hw1", allocation=0)])),
    ("CreateProject", _create(hardware_list=[pb.HardwareItem(hardware_id=" ", allocation=1)])),
    ("JoinProject", pb.MembershipRequest(project_id="P001", org_id="AUS")),
    ("LeaveProject", pb.MembershipRequest(org_id="AUS", user_id="u_bob")),
    ("GetProject", pb.GetProjectRequest(project_id="P001")),
    ("GetProject", pb.GetProjectRequest(org_id="AUS")),
    ("GetUnitPrice", pb.GetUnitPriceRequest(category="  ")),
    ("GetDepartmentSpend", pb.GetDepartmentSpendRequest(keyword="ab")),
    ("GetBudgetContext", pb.GetBudgetContextRequest(org_id="AUS", budget=1)),
    ("GetBudgetContext", pb.GetBudgetContextRequest(
        budget=1, items=[pb.BudgetItem(description="x", quantity=1)],
    )),
    ("GetBudgetContext", pb.GetBudgetContextRequest(
        org_id="AUS", budget=-1, items=[pb.BudgetItem(description="x", quantity=1)],
    )),
    ("GetBudgetContext", pb.GetBudgetContextRequest(
        org_id="AUS", budget=1, items=[pb.BudgetItem(description="x", quantity=0)],
    )),
]


@pytest.mark.asyncio
@pytest.mark.parametrize("method, request_message", INVALID_REQUESTS)
async def test_invalid_requests_never_reach_the_projects_api(service, method, request_message):
    projects, stub = service

    with pytest.raises(grpc.aio.AioRpcError) as error:
        await getattr(stub, method)(request_message)

    assert error.value.code() == grpc.StatusCode.INVALID_ARGUMENT
    assert error.value.details()
    assert projects.calls == []


@pytest.mark.asyncio
async def test_valid_requests_are_forwarded(service):
    projects, stub = service

    created = await stub.CreateProject(_create())
    price = await stub.GetUnitPrice(pb.GetUnitPriceRequest(category="Laptops"))
    spend = await stub.GetDepartmentSpend(pb.GetDepartmentSpendRequest(keyword="laptop"))
    left = await stub.LeaveProject(
        pb.MembershipRequest(project_id="P001", org_id="AUS", user_id="u_bob")
    )

    assert created.success
    assert price.austin.available is False
    assert not spend.keyword
    assert left.success
    assert left.error_message == ""
    assert projects.calls == [
        "create_project", "get_unit_price", "get_department_spend", "leave_project",
    ]


@pytest.mark.asyncio
async def test_upstream_client_requires_a_target_and_supports_tls():
    with pytest.raises(ValueError, match="PROJECTS_GRPC_TARGET"):
        ProjectsGrpcClient(target="  ")

    secure = ProjectsGrpcClient(target="projects.example.test:443", use_tls=True)
    await secure.close()

    channel = grpc.aio.insecure_channel("127.0.0.1:1")
    shared = ProjectsGrpcClient(target="ignored", channel=channel)
    assert shared.channel is channel
    await shared.close()
