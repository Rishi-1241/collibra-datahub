from typing import Iterable

from datahub.emitter.mcp import MetadataChangeProposalWrapper
from datahub.emitter.rest_emitter import DatahubRestEmitter


class DataHubLoader:
    def __init__(
        self,
        gms_url: str,
        token: str | None = None,
    ) -> None:
        self.gms_url = gms_url
        self.token = token
        self.emitter = DatahubRestEmitter(
            gms_server=gms_url,
            token=token,
        )

    def test_connection(self) -> None:
        print(f"Testing DataHub connection: {self.gms_url}")

        try:
            self.emitter.test_connection()
            print("DataHub connection OK")
        except AttributeError:
            print("DataHub emitter has no test_connection method. Skipping explicit test.")
        except Exception as exc:
            raise RuntimeError(f"DataHub connection failed: {exc}") from exc

    def emit(
        self,
        mcps: Iterable[MetadataChangeProposalWrapper],
        dry_run: bool = False,
    ) -> None:
        mcps = list(mcps)

        if dry_run:
            print("DRY RUN enabled. Nothing will be written to DataHub.")
            print(f"MCP count: {len(mcps)}")

            for idx, mcp in enumerate(mcps[:50], start=1):
                print(f"{idx}. {mcp.entityUrn}")

            if len(mcps) > 50:
                print(f"... and {len(mcps) - 50} more")

            return

        print(f"Emitting MCPs to DataHub: {len(mcps)}")

        for idx, mcp in enumerate(mcps, start=1):
            try:
                self.emitter.emit_mcp(mcp)
            except AttributeError:
                self.emitter.emit(mcp)

            if idx % 50 == 0:
                print(f"Emitted {idx}/{len(mcps)} MCPs")

        print("DataHub load completed.")