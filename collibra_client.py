from typing import Any
import requests
from requests.auth import HTTPBasicAuth
from tenacity import retry, stop_after_attempt, wait_exponential


class CollibraClient:
    """
    Very small Collibra REST client for POC.

    If your Collibra environment exposes slightly different endpoint paths,
    update ENDPOINTS below only.
    """

    ENDPOINTS = {
        "domains": "/rest/2.0/domains",
        "communities": "/rest/2.0/communities",
        "assets": "/rest/2.0/assets",
        "attributes": "/rest/2.0/attributes",
        "relations": "/rest/2.0/relations",
    }

    def __init__(
        self,
        base_url: str,
        username: str,
        password: str,
        page_size: int = 100,
        verify_ssl: bool = True,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.page_size = page_size
        self.verify_ssl = verify_ssl

        self.session = requests.Session()
        self.session.auth = HTTPBasicAuth(username, password)
        self.session.headers.update(
            {
                "Accept": "application/json",
                "Content-Type": "application/json",
            }
        )

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=8))
    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        url = f"{self.base_url}{path}"
        response = self.session.get(
            url,
            params=params or {},
            timeout=60,
            verify=self.verify_ssl,
        )

        if response.status_code >= 400:
            raise RuntimeError(
                f"Collibra API failed: {response.status_code} {response.text[:500]}"
            )

        return response.json()

    @staticmethod
    def _extract_items(response_json: Any) -> list[dict[str, Any]]:
        """
        Collibra responses commonly use:
        {"results": [...]}

        But this helper also supports:
        [...]
        {"data": [...]}
        {"items": [...]}
        """
        if isinstance(response_json, list):
            return response_json

        if isinstance(response_json, dict):
            for key in ("results", "data", "items"):
                value = response_json.get(key)
                if isinstance(value, list):
                    return value

        return []

    def _get_paginated(
        self,
        path: str,
        base_params: dict[str, Any] | None = None,
        max_items: int | None = None,
    ) -> list[dict[str, Any]]:
        all_items: list[dict[str, Any]] = []
        offset = 0

        while True:
            params = dict(base_params or {})
            params["limit"] = self.page_size
            params["offset"] = offset

            response_json = self._get(path, params=params)
            items = self._extract_items(response_json)

            if not items:
                break

            all_items.extend(items)

            if max_items is not None and len(all_items) >= max_items:
                return all_items[:max_items]

            if len(items) < self.page_size:
                break

            offset += self.page_size

        return all_items

    def get_domains(self) -> list[dict[str, Any]]:
        print("Fetching Collibra domains...")
        items = self._get_paginated(self.ENDPOINTS["domains"])
        print(f"Fetched domains: {len(items)}")
        return items

    def get_communities(self) -> list[dict[str, Any]]:
        print("Fetching Collibra communities...")
        items = self._get_paginated(self.ENDPOINTS["communities"])
        print(f"Fetched communities: {len(items)}")
        return items

    def get_assets(self, max_items: int | None = None) -> list[dict[str, Any]]:
        print("Fetching Collibra assets...")
        items = self._get_paginated(self.ENDPOINTS["assets"], max_items=max_items)
        print(f"Fetched assets: {len(items)}")
        return items

    def get_glossary_assets(self, max_items: int | None = None) -> list[dict[str, Any]]:
        print("Fetching Collibra Business Glossary assets...")
        items = self._get_paginated(
            self.ENDPOINTS["assets"],
            base_params={"typePublicId": "Glossary"},
            max_items=max_items,
        )
        print(f"Fetched glossary assets: {len(items)}")
        return items

    def get_attributes(
        self,
        asset_ids: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        print("Fetching Collibra attributes (classifications)...")

        if not asset_ids:
            items = self._get_paginated(self.ENDPOINTS["attributes"])
            print(f"Fetched attributes: {len(items)}")
            return items

        all_items: list[dict[str, Any]] = []

        for idx, asset_id in enumerate(asset_ids, start=1):
            print(f"Fetching attributes for asset {idx}/{len(asset_ids)}: {asset_id}")
            try:
                items = self._get_paginated(
                    self.ENDPOINTS["attributes"],
                    base_params={"assetId": asset_id},
                )
                all_items.extend(items)
            except Exception as exc:
                print(f"Warning: failed to fetch attributes for {asset_id}: {exc}")

        print(f"Fetched attributes: {len(all_items)}")
        return all_items

    def get_data_dictionary_attributes(
        self,
        asset_ids: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        print("Fetching Collibra Data Dictionary attributes...")

        if not asset_ids:
            items = self._get_paginated(
                self.ENDPOINTS["attributes"],
                base_params={"typePublicId": "DataDictionary"},
            )
            print(f"Fetched data dictionary attributes: {len(items)}")
            return items

        all_items: list[dict[str, Any]] = []

        for idx, asset_id in enumerate(asset_ids, start=1):
            print(f"Fetching data dictionary attrs for asset {idx}/{len(asset_ids)}: {asset_id}")
            try:
                items = self._get_paginated(
                    self.ENDPOINTS["attributes"],
                    base_params={"assetId": asset_id, "typePublicId": "DataDictionary"},
                )
                all_items.extend(items)
            except Exception as exc:
                print(f"Warning: failed to fetch data dictionary attrs for {asset_id}: {exc}")

        print(f"Fetched data dictionary attributes: {len(all_items)}")
        return all_items

    def get_relations(
        self,
        source_asset_ids: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        print("Fetching Collibra relations...")

        if not source_asset_ids:
            items = self._get_paginated(self.ENDPOINTS["relations"])
            print(f"Fetched relations: {len(items)}")
            return items

        all_items: list[dict[str, Any]] = []

        for idx, asset_id in enumerate(source_asset_ids, start=1):
            print(f"Fetching relations for source asset {idx}/{len(source_asset_ids)}: {asset_id}")
            try:
                items = self._get_paginated(
                    self.ENDPOINTS["relations"],
                    base_params={"sourceId": asset_id},
                )
                all_items.extend(items)
            except Exception as exc:
                print(f"Warning: failed to fetch relations for {asset_id}: {exc}")

        print(f"Fetched relations: {len(all_items)}")
        return all_items