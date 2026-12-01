import grpc
import pytest
import pytest_asyncio

from app.modules.projects.grpc_client import ProjectsGrpcClient
from app.modules.projects.grpc_service import ProjectsService
from proto import projects_pb2 as pb
from proto import projects_pb2_grpc as pb_grpc
from proto import projects_pb2 as upb
from proto import projects_pb2_grpc as upb_grpc


class FakeProjectsUpstream(upb_grpc.ProjectsServiceServicer):
    def __init__(self):
        self.projects = {}
        self.search_requests = []
        self.refusal = ""

    async def CreateProject(self, request, context):
        if self.refusal:
            return upb.CreateProjectResponse(success=False, error_message=self.refusal)
        key = (request.org_id, request.project_id)
        if key in self.projects:
            await context.abort(grpc.StatusCode.ALREADY_EXISTS, "Project already exists")
        project = upb.Project(
            org_id=request.org_id,
            project_id=request.project_id,
            project_name=request.project_name,
            project_desc=request.project_desc,
            creator_id=request.creator_id,
            budget=request.budget,
            hardware_list=request.hardware_list,
            joined_users=[request.creator_id],
        )
        self.projects[key] = project
        return upb.CreateProjectResponse(success=True)

    async def JoinProject(self, request, context):
        if self.refusal:
            return upb.MembershipResponse(success=False, error_message=self.refusal)
        project = self.projects.get((request.org_id, request.project_id))
        if project is None:
            await context.abort(grpc.StatusCode.NOT_FOUND, "Project not found")
        if request.user_id in project.joined_users:
            await context.abort(grpc.StatusCode.ALREADY_EXISTS, "User already joined")
        project.joined_users.append(request.user_id)
        return upb.MembershipResponse(success=True)

    async def LeaveProject(self, request, context):
        if self.refusal:
            return upb.MembershipResponse(success=False, error_message=self.refusal)
        project = self.projects.get((request.org_id, request.project_id))
        if project is None:
            await context.abort(grpc.StatusCode.NOT_FOUND, "Project not found")
        if request.user_id not in project.joined_users:
            await context.abort(grpc.StatusCode.FAILED_PRECONDITION, "User is not a member")
        project.joined_users.remove(request.user_id)
        return upb.MembershipResponse(success=True)

    async def SearchProjects(self, request, context):
        self.search_requests.append(request)
        return upb.SearchProjectsResponse(project_list=[
            upb.ProjectSummary(
                project_id=p.project_id,
                project_name=p.project_name,
                org_id=p.org_id,
                joined_users=p.joined_users,
            )
            for p in self.projects.values()
            if (not request.HasField("org_id") or p.org_id == request.org_id)
            and (not request.HasField("user_id") or request.user_id in p.joined_users)
        ])

    async def GetProject(self, request, context):
        project = self.projects.get((request.org_id, request.project_id))
        if project is None:
            await context.abort(grpc.StatusCode.NOT_FOUND, "Project not found")
        return upb.GetProjectResponse(project_info=project)

    async def GetUnitPrice(self, request, context):
        return upb.GetUnitPriceResponse(
            category=request.category,
            austin=upb.SourceUnitPrice(
                available=True,
                stats=upb.PriceStats(median=443, low=117, high=1281.26, purchases=3585),
            ),
            dallas=upb.SourceUnitPrice(available=False),
            texas=upb.SourceUnitPrice(available=False),
        )

    async def GetDepartmentSpend(self, request, context):
        await context.abort(grpc.StatusCode.UNAVAILABLE, "price data is unavailable right now")

    async def GetBudgetContext(self, request, context):
        return upb.GetBudgetContextResponse(
            org_id=request.org_id,
            budget=request.budget,
            unpriced_items=len(request.items),
        )


@pytest_asyncio.fixture
async def bff():
    fake = FakeProjectsUpstream()
    upstream = grpc.aio.server()
    upb_grpc.add_ProjectsServiceServicer_to_server(fake, upstream)
    upstream_port = upstream.add_insecure_port("127.0.0.1:0")
    await upstream.start()

    client = ProjectsGrpcClient(target=f"127.0.0.1:{upstream_port}", timeout=5)
    server = grpc.aio.server()
    pb_grpc.add_ProjectsServiceServicer_to_server(ProjectsService(client), server)
    port = server.add_insecure_port("127.0.0.1:0")
    await server.start()
    channel = grpc.aio.insecure_channel(f"127.0.0.1:{port}")

    try:
        yield fake, pb_grpc.ProjectsServiceStub(channel)
    finally:
        await channel.close()
        await server.stop(grace=0)
        await client.close()
        await upstream.stop(grace=0)


async def _create(stub, project_id="P001"):
    return await stub.CreateProject(pb.CreateProjectRequest(
        creator_id="u_alice",
        project_id=project_id,
        project_name="Office Equipment",
        project_desc="Purchase office hardware",
        org_id="AUS",
        budget=5000,
        hardware_list=[pb.HardwareItem(hardware_id="HW001", allocation=2)],
    ))


@pytest.mark.asyncio
async def test_project_lifecycle_through_upstream_grpc(bff):
    fake, stub = bff

    created = await _create(stub)
    assert created.success

    joined = await stub.JoinProject(
        pb.MembershipRequest(project_id="P001", org_id="AUS", user_id="u_bob")
    )
    assert joined.success

    found = await stub.SearchProjects(pb.SearchProjectsRequest(org_id="AUS"))
    assert [p.project_id for p in found.project_list] == ["P001"]
    assert fake.search_requests[-1].org_id == "AUS"
    assert not fake.search_requests[-1].HasField("project_id")

    assert fake.projects[("AUS", "P001")].joined_users == ["u_alice", "u_bob"]

    info = (await stub.GetProject(pb.GetProjectRequest(project_id="P001", org_id="AUS"))).project_info
    assert info.creator_id == "u_alice"
    assert info.project_desc == "Purchase office hardware"
    assert info.budget == 5000
    assert [(h.hardware_id, h.allocation) for h in info.hardware_list] == [("HW001", 2)]

    left = await stub.LeaveProject(
        pb.MembershipRequest(project_id="P001", org_id="AUS", user_id="u_bob")
    )
    assert left.success


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "call, code",
    [
        (lambda stub: _create(stub), grpc.StatusCode.ALREADY_EXISTS),
        (
            lambda stub: stub.GetProject(pb.GetProjectRequest(project_id="nope", org_id="AUS")),
            grpc.StatusCode.NOT_FOUND,
        ),
        (
            lambda stub: stub.LeaveProject(
                pb.MembershipRequest(project_id="P001", org_id="AUS", user_id="u_carol")
            ),
            grpc.StatusCode.FAILED_PRECONDITION,
        ),
        (
            lambda stub: stub.GetDepartmentSpend(pb.GetDepartmentSpendRequest(keyword="laptop")),
            grpc.StatusCode.UNAVAILABLE,
        ),
    ],
)
async def test_upstream_status_codes_pass_through(bff, call, code):
    _, stub = bff
    await _create(stub)

    with pytest.raises(grpc.aio.AioRpcError) as error:
        await call(stub)

    assert error.value.code() == code
    assert error.value.details()


@pytest.mark.asyncio
async def test_unit_price_returns_upstream_fields(bff):
    _, stub = bff

    result = await stub.GetUnitPrice(pb.GetUnitPriceRequest(category="Laptops"))

    assert result.category == "Laptops"
    assert result.austin.available is True
    assert result.austin.stats.median == 443
    assert result.austin.stats.purchases == 3585
    assert result.dallas.available is False
    assert not result.dallas.HasField("stats")


@pytest.mark.asyncio
async def test_budget_context_reaches_upstream_with_org_budget_and_items(bff):
    _, stub = bff

    result = await stub.GetBudgetContext(pb.GetBudgetContextRequest(
        org_id="AUS",
        budget=2500,
        items=[
            pb.BudgetItem(description="Laptops", quantity=2),
            pb.BudgetItem(description="Monitors", quantity=3),
        ],
    ))

    assert result.org_id == "AUS"
    assert result.budget == 2500
    assert result.unpriced_items == 2
    assert not result.HasField("within_budget")


@pytest.mark.asyncio
async def test_search_sends_only_the_filters_that_were_set(bff):
    fake, stub = bff
    await _create(stub)

    await stub.SearchProjects(pb.SearchProjectsRequest(project_id="P001"))

    assert fake.search_requests[-1].project_id == "P001"
    assert not fake.search_requests[-1].HasField("org_id")
    assert not fake.search_requests[-1].HasField("user_id")


@pytest.mark.asyncio
async def test_upstream_refusal_in_the_response_body_is_reported(bff):
    fake, stub = bff
    fake.refusal = "Budget exceeds the agency limit"
    membership = pb.MembershipRequest(project_id="P001", org_id="AUS", user_id="u_bob")

    for result in (
        await _create(stub),
        await stub.JoinProject(membership),
        await stub.LeaveProject(membership),
    ):
        assert not result.success
        assert result.error_message == "Budget exceeds the agency limit"

    assert fake.projects == {}


@pytest.mark.asyncio
async def test_empty_upstream_response_still_counts_as_success(bff, monkeypatch):
    fake, stub = bff

    async def create(request, context):
        return upb.CreateProjectResponse()

    monkeypatch.setattr(fake, "CreateProject", create)

    result = await _create(stub)

    assert result.success
