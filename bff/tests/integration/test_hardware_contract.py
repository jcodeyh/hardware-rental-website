"""The BFF serves hardware.v1 as is and adds website routes on top (QR, availability, delete)."""
import grpc
import pytest
import pytest_asyncio

from app.modules.hardware.grpc_client import HardwareGrpcClient
from app.modules.hardware.grpc_service import add_hardware_services
from proto import hardware_pb2 as pb
from proto import hardware_pb2_grpc as pb_grpc
from tests.fakes.hardware_upstream import CODE, PNG, TEAM, start_fake_hardware


@pytest_asyncio.fixture
async def bff():
    upstream, upstream_server, target = await start_fake_hardware()
    upstream.add_hardware("hw1", "Monitor", "Monitor", 10)
    upstream.add_hardware("hw0", "Empty", "Misc", 0)
    client = HardwareGrpcClient(target, TEAM, CODE, timeout=5, use_tls=False)
    server = grpc.aio.server()
    add_hardware_services(server, client)
    port = server.add_insecure_port("127.0.0.1:0")
    await server.start()
    channel = grpc.aio.insecure_channel(f"127.0.0.1:{port}")
    try:
        yield upstream, channel
    finally:
        await channel.close()
        await server.stop(grace=0)
        await client.close()
        await upstream_server.stop(grace=0)


@pytest.mark.asyncio
async def test_every_hardware_rpc_in_the_contract_is_served():
    served = {
        name for name in dir(pb_grpc.HardwareServiceServicer) if not name.startswith("_")
    }
    from app.modules.hardware.grpc_service import HardwareService

    for method in pb.DESCRIPTOR.services_by_name["HardwareService"].methods:
        assert method.name in served
        assert getattr(HardwareService, method.name) is not getattr(
            pb_grpc.HardwareServiceServicer, method.name
        )


@pytest.mark.asyncio
async def test_qr_is_forwarded_with_team_credentials(bff):
    upstream, channel = bff
    stub = pb_grpc.HardwareServiceStub(channel)
    qr = await stub.GetHardwareQr(pb.GetHardwareRequest(hardware_id="hw1"))
    assert qr.png == PNG
    assert qr.content_type == "image/png"
    assert qr.payload == "hardware:hw1"
    assert qr.hardware.id == "hw1"

    with pytest.raises(grpc.aio.AioRpcError) as error:
        await stub.GetHardwareQr(pb.GetHardwareRequest(hardware_id="nope"))
    assert error.value.code() == grpc.StatusCode.NOT_FOUND


@pytest.mark.asyncio
async def test_availability_returns_vendor_alternatives_only_when_out_of_stock(bff):
    _, channel = bff
    stub = pb_grpc.HardwareServiceStub(channel)
    ok = await stub.GetAvailability(pb.GetHardwareRequest(hardware_id="hw1"))
    assert ok.availability == "available" and not ok.alternatives
    empty = await stub.GetAvailability(pb.GetHardwareRequest(hardware_id="hw0"))
    assert empty.availability == "unavailable"
    assert empty.alternatives[0].vendor == "Acme"
    assert empty.alternative_lookup_status == "temporarily_unavailable"


@pytest.mark.asyncio
async def test_auth_service_passes_the_callers_bearer_token_not_the_team_code(bff):
    _, channel = bff
    stub = pb_grpc.AuthServiceStub(channel)
    me = await stub.Me(pb.MeRequest(), metadata=(("authorization", "Bearer tok"),))
    assert me.name == "team-a" and list(me.roles) == ["admin"]
    with pytest.raises(grpc.aio.AioRpcError) as error:
        await stub.Me(pb.MeRequest())
    assert error.value.code() == grpc.StatusCode.UNAUTHENTICATED


@pytest.mark.asyncio
async def test_ops_ready_is_forwarded(bff):
    _, channel = bff
    assert (await pb_grpc.OpsServiceStub(channel).Ready(pb.ReadyRequest())).status == "ready"
