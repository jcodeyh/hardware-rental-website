import grpc
import pytest

from app import grpc_server, serve
from app.core.config import Settings
from app.http_api import app
from app.modules.hardware.grpc_client import HardwareGrpcClient
from app.modules.projects.grpc_client import ProjectsGrpcClient
from app.modules.projects.rest_client import ProjectsRestClient
from proto import projects_pb2 as pb
from proto import projects_pb2_grpc as pb_grpc


def _settings(**values):
    fields = {
        "grpc_host": "127.0.0.1",
        "grpc_port": 0,
        "projects_api_base_url": "",
        "projects_grpc_target": "",
        "hardware_grpc_target": "",
        "hardware_team_code": "",
        "hardware_grpc_tls": False,
        "users_grpc_target": "",
        "users_grpc_tls": False,
        "vendors_grpc_target": "",
        "vendors_grpc_tls": False,
        "session_secret": "",
    }
    fields.update(values)
    return Settings(_env_file=None, **fields)


def _use(monkeypatch, module, **values):
    settings = _settings(**values)
    monkeypatch.setattr(module, "get_settings", lambda: settings)
    return settings


class FakeRuntime:
    def __init__(self):
        self.closed = False
        self.waited = False
        self.server = self

    async def wait_for_termination(self):
        self.waited = True

    async def close(self):
        self.closed = True


@pytest.mark.asyncio
async def test_runtime_needs_a_projects_backend(monkeypatch):
    _use(monkeypatch, grpc_server)

    with pytest.raises(ValueError, match="PROJECTS_GRPC_TARGET or PROJECTS_API_BASE_URL"):
        await grpc_server.start_grpc_runtime()


@pytest.mark.asyncio
async def test_runtime_with_rest_projects_and_no_hardware(monkeypatch):
    _use(monkeypatch, grpc_server, projects_api_base_url="https://projects.example.test")

    runtime = await grpc_server.start_grpc_runtime()

    try:
        assert len(runtime.clients) == 1
        assert isinstance(runtime.clients[0], ProjectsRestClient)
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_runtime_prefers_grpc_projects_and_adds_hardware(monkeypatch):
    _use(
        monkeypatch, grpc_server,
        projects_api_base_url="https://projects.example.test",
        projects_grpc_target="127.0.0.1:1",
        hardware_grpc_target="127.0.0.1:1",
        hardware_team_code="code",
    )

    runtime = await grpc_server.start_grpc_runtime()

    try:
        assert [type(client) for client in runtime.clients] == [ProjectsGrpcClient, HardwareGrpcClient]
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_runtime_serves_validation_errors_on_the_bound_port(monkeypatch):
    _use(monkeypatch, grpc_server, projects_api_base_url="https://projects.example.test")
    ports = []
    make_server = grpc.aio.server

    def recording_server():
        server = make_server()
        add_port = server.add_insecure_port

        def add_insecure_port(address):
            ports.append(add_port(address))
            return ports[-1]

        server.add_insecure_port = add_insecure_port
        return server

    monkeypatch.setattr(grpc_server.grpc.aio, "server", recording_server)

    runtime = await grpc_server.start_grpc_runtime()

    try:
        async with grpc.aio.insecure_channel(f"127.0.0.1:{ports[0]}") as channel:
            with pytest.raises(grpc.aio.AioRpcError) as error:
                await pb_grpc.ProjectsServiceStub(channel).GetProject(pb.GetProjectRequest())
        assert error.value.code() == grpc.StatusCode.INVALID_ARGUMENT
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_runtime_cleans_up_when_configuration_is_invalid(monkeypatch):
    _use(
        monkeypatch, grpc_server,
        projects_api_base_url="https://projects.example.test",
        projects_hardware_field="amount",
    )

    with pytest.raises(ValueError, match="allocation or capacity"):
        await grpc_server.start_grpc_runtime()


@pytest.mark.asyncio
async def test_runtime_closes_clients_when_the_port_cannot_be_bound(monkeypatch):
    _use(monkeypatch, grpc_server, projects_api_base_url="https://projects.example.test")
    closed = []

    class UnbindableServer:
        def add_generic_rpc_handlers(self, handlers):
            pass

        def add_registered_method_handlers(self, service_name, method_handlers):
            pass

        def add_insecure_port(self, address):
            return 0

        async def stop(self, grace):
            closed.append("server")

    real_close = ProjectsRestClient.close

    async def close(self):
        closed.append("client")
        await real_close(self)

    monkeypatch.setattr(grpc_server.grpc.aio, "server", UnbindableServer)
    monkeypatch.setattr(ProjectsRestClient, "close", close)

    with pytest.raises(RuntimeError, match="Cannot bind gRPC server to 127.0.0.1:0"):
        await grpc_server.start_grpc_runtime()

    assert closed == ["server", "client"]


@pytest.mark.asyncio
async def test_serve_closes_the_runtime_after_termination(monkeypatch):
    runtime = FakeRuntime()

    async def start():
        return runtime

    monkeypatch.setattr(grpc_server, "start_grpc_runtime", start)

    await grpc_server.serve()

    assert runtime.waited
    assert runtime.closed


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "values, message",
    [
        ({"grpc_host": "0.0.0.0", "session_secret": "s"}, "GRPC_HOST=127.0.0.1"),
        ({"session_secret": ""}, "SESSION_SECRET is required"),
    ],
)
async def test_main_checks_settings_before_starting_anything(monkeypatch, values, message):
    _use(monkeypatch, serve, **values)
    started = []

    async def start():
        started.append(True)
        return FakeRuntime()

    monkeypatch.setattr(serve, "start_grpc_runtime", start)

    with pytest.raises(ValueError, match=message):
        await serve.main()

    assert started == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "values, message",
    [
        ({}, "USERS_GRPC_TARGET is required"),
        ({"users_grpc_target": "127.0.0.1:1"}, "VENDORS_GRPC_TARGET is required"),
    ],
)
async def test_main_requires_users_and_vendors_targets(monkeypatch, values, message):
    _use(monkeypatch, serve, session_secret="s", **values)

    async def start():
        return FakeRuntime()

    monkeypatch.setattr(serve, "start_grpc_runtime", start)

    try:
        with pytest.raises(ValueError, match=message):
            await serve.main()
    finally:
        await app.state.grpc_channel.close()
        app.state.grpc_channel = None
        users = getattr(app.state, "users", None)
        if users is not None:
            await users.close()
        app.state.users = None


@pytest.mark.asyncio
async def test_main_wires_clients_then_closes_everything(monkeypatch):
    _use(
        monkeypatch, serve,
        session_secret="s",
        users_grpc_target="127.0.0.1:1",
        vendors_grpc_target="127.0.0.1:1",
    )
    runtime = FakeRuntime()
    served = []
    closed = []

    async def start():
        return runtime

    class FakeServer:
        def __init__(self, config):
            self.config = config

        async def serve(self):
            served.append((self.config.app, self.config.port))
            assert app.state.grpc_channel is not None
            for name in ("users", "vendors"):
                client = getattr(app.state, name)
                real_close = client.close

                async def close(name=name, real_close=real_close):
                    closed.append(name)
                    await real_close()

                client.close = close

    monkeypatch.setattr(serve, "start_grpc_runtime", start)
    monkeypatch.setattr(serve.uvicorn, "Server", FakeServer)

    try:
        await serve.main()
    finally:
        app.state.grpc_channel = None
        app.state.users = None
        app.state.vendors = None

    assert served == [(app, 8002)]
    assert closed == ["vendors", "users"]
    assert runtime.closed
