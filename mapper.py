import re
from typing import Any

import datahub.emitter.mce_builder as builder
import datahub.metadata.schema_classes as models
from datahub.emitter.mcp import MetadataChangeProposalWrapper


class DataHubMapper:
    """
    Very simple Collibra -> DataHub mapper.

    POC rules:
    - Domain -> DataHub Domain
    - Business Term / Term / Glossary Term -> DataHub GlossaryTerm
    - Table / View / Dataset / Data Set / unknown -> DataHub Dataset
    - Attributes -> description + customProperties
    - Relations -> customProperties only for now
    """

    BUSINESS_TERM_TYPES = {
        "business term",
        "term",
        "glossary term",
    }

    DATASET_TYPES = {
        "table",
        "view",
        "dataset",
        "data set",
        "file",
        "report",
        "dashboard",
    }

    COLUMN_TYPES = {
        "column",
        "field",
    }

    DESCRIPTION_KEYS = {
        "description",
        "definition",
        "business definition",
        "notes",
        "summary",
    }

    def __init__(
        self,
        datahub_env: str = "PROD",
        default_platform: str = "collibra",
    ) -> None:
        self.datahub_env = datahub_env
        self.default_platform = default_platform

    def to_mcps(
        self,
        stitched_assets: list[dict[str, Any]],
    ) -> list[MetadataChangeProposalWrapper]:
        mcps: list[MetadataChangeProposalWrapper] = []

        mcps.extend(self._create_platform_mcps())

        seen_domain_ids: set[str] = set()

        for asset in stitched_assets:
            domain_id = asset.get("domain_id")
            domain_name = asset.get("domain_name")

            if domain_id and domain_id not in seen_domain_ids:
                mcps.extend(self._create_domain_mcps(domain_id, domain_name))
                seen_domain_ids.add(domain_id)

        for asset in stitched_assets:
            if asset.get("is_glossary") or self._normalize(asset.get("asset_type")) in self.BUSINESS_TERM_TYPES:
                mcps.extend(self._create_glossary_term_mcps(asset))
            else:
                mcps.extend(self._create_dataset_mcps(asset))

        print(f"Created DataHub MCPs: {len(mcps)}")
        return mcps

    def _create_platform_mcps(self) -> list[MetadataChangeProposalWrapper]:
        platform_urn = f"urn:li:dataPlatform:{self.default_platform}"

        try:
            aspect = models.DataPlatformInfoClass(
                name=self.default_platform,
                displayName=self.default_platform.title(),
                type=models.PlatformTypeClass.OTHERS,
                datasetNameDelimiter=".",
            )
        except Exception:
            aspect = models.DataPlatformInfoClass(
                name=self.default_platform,
                displayName=self.default_platform.title(),
                type="OTHERS",
                datasetNameDelimiter=".",
            )

        return [
            MetadataChangeProposalWrapper(
                entityUrn=platform_urn,
                aspect=aspect,
            )
        ]

    def _create_domain_mcps(
        self,
        domain_id: str,
        domain_name: str | None,
    ) -> list[MetadataChangeProposalWrapper]:
        domain_urn = self._domain_urn(domain_id, domain_name)
        name = domain_name or domain_id

        aspect = self._safe_create_aspect(
            models.DomainPropertiesClass,
            name=name,
            description=f"Migrated from Collibra domain {domain_id}",
            customProperties={
                "collibra_domain_id": domain_id,
                "source": "collibra",
            },
        )

        return [
            MetadataChangeProposalWrapper(
                entityUrn=domain_urn,
                aspect=aspect,
            ),
            MetadataChangeProposalWrapper(
                entityUrn=domain_urn,
                aspect=models.StatusClass(removed=False),
            ),
        ]

    def _create_glossary_term_mcps(
        self,
        asset: dict[str, Any],
    ) -> list[MetadataChangeProposalWrapper]:
        term_urn = self._glossary_term_urn(asset)
        description = self._find_description(asset)
        display_name = asset.get("name") or asset.get("asset_id")

        custom_props = self._custom_properties(asset)

        aspect = self._safe_create_aspect(
            models.GlossaryTermInfoClass,
            name=display_name,
            definition=description,
            termSource="EXTERNAL",
            customProperties=custom_props,
        )

        mcps = [
            MetadataChangeProposalWrapper(
                entityUrn=term_urn,
                aspect=aspect,
            ),
            MetadataChangeProposalWrapper(
                entityUrn=term_urn,
                aspect=models.StatusClass(removed=False),
            ),
        ]

        domain_urn = self._domain_urn_from_asset(asset)
        if domain_urn:
            mcps.append(
                MetadataChangeProposalWrapper(
                    entityUrn=term_urn,
                    aspect=models.DomainsClass(domains=[domain_urn]),
                )
            )

        return mcps

    def _create_dataset_mcps(
        self,
        asset: dict[str, Any],
    ) -> list[MetadataChangeProposalWrapper]:
        dataset_urn = self._dataset_urn(asset)
        description = self._find_description(asset)
        name = asset.get("name") or asset.get("asset_id")
        custom_props = self._custom_properties(asset)

        aspect = self._safe_create_aspect(
            models.DatasetPropertiesClass,
            name=name,
            description=description,
            customProperties=custom_props,
        )

        mcps = [
            MetadataChangeProposalWrapper(
                entityUrn=dataset_urn,
                aspect=aspect,
            ),
            MetadataChangeProposalWrapper(
                entityUrn=dataset_urn,
                aspect=models.StatusClass(removed=False),
            ),
        ]

        domain_urn = self._domain_urn_from_asset(asset)
        if domain_urn:
            mcps.append(
                MetadataChangeProposalWrapper(
                    entityUrn=dataset_urn,
                    aspect=models.DomainsClass(domains=[domain_urn]),
                )
            )

        return mcps

    def _custom_properties(self, asset: dict[str, Any]) -> dict[str, str]:
        outgoing_relations = asset.get("outgoing_relations") or []
        incoming_relations = asset.get("incoming_relations") or []
        attributes = asset.get("attributes") or []
        dd_attributes = asset.get("data_dictionary_attributes") or []

        relation_types = sorted(
            {
                str(rel.get("relation_type"))
                for rel in outgoing_relations + incoming_relations
                if rel.get("relation_type")
            }
        )

        custom_props = {
            "source": "collibra",
            "collibra_asset_id": str(asset.get("asset_id") or ""),
            "collibra_asset_type": str(asset.get("asset_type") or ""),
            "collibra_status": str(asset.get("status") or ""),
            "collibra_domain_id": str(asset.get("domain_id") or ""),
            "collibra_domain_name": str(asset.get("domain_name") or ""),
            "collibra_community_id": str(asset.get("community_id") or ""),
            "collibra_community_name": str(asset.get("community_name") or ""),
            "collibra_is_glossary": str(asset.get("is_glossary") or False).lower(),
            "collibra_attribute_count": str(len(attributes)),
            "collibra_dd_attribute_count": str(len(dd_attributes)),
            "collibra_outgoing_relation_count": str(len(outgoing_relations)),
            "collibra_incoming_relation_count": str(len(incoming_relations)),
            "collibra_relation_types": ", ".join(relation_types),
        }

        for attr in attributes[:20]:
            attr_type = attr.get("attribute_type")
            attr_value = attr.get("value")

            if attr_type and attr_value is not None:
                key = f"collibra_attr_{self._slug(attr_type)[:40]}"
                custom_props[key] = str(attr_value)[:500]

        for attr in dd_attributes[:20]:
            attr_type = attr.get("attribute_type")
            attr_value = attr.get("value")

            if attr_type and attr_value is not None:
                key = f"collibra_dd_{self._slug(attr_type)[:40]}"
                custom_props[key] = str(attr_value)[:500]

        return custom_props

    def _find_description(self, asset: dict[str, Any]) -> str:
        attributes = asset.get("attributes") or []

        for attr in attributes:
            attr_type = self._normalize(attr.get("attribute_type"))
            value = attr.get("value")

            if attr_type in self.DESCRIPTION_KEYS and value:
                return str(value)

            if any(key in attr_type for key in self.DESCRIPTION_KEYS) and value:
                return str(value)

        asset_id = asset.get("asset_id")
        name = asset.get("name") or asset_id
        return f"Migrated from Collibra asset {name} ({asset_id})"

    def _domain_urn_from_asset(self, asset: dict[str, Any]) -> str | None:
        domain_id = asset.get("domain_id")
        domain_name = asset.get("domain_name")

        if not domain_id:
            return None

        return self._domain_urn(domain_id, domain_name)

    def _domain_urn(
        self,
        domain_id: str,
        domain_name: str | None,
    ) -> str:
        # Use Collibra ID for stability. Name can change, ID should not.
        slug = self._slug(domain_id or domain_name or "unknown-domain")
        return f"urn:li:domain:collibra_{slug}"

    def _glossary_term_urn(self, asset: dict[str, Any]) -> str:
        domain_part = self._slug(asset.get("domain_id") or "no_domain")
        asset_part = self._slug(asset.get("asset_id") or asset.get("name") or "unknown_term")
        return f"urn:li:glossaryTerm:collibra.{domain_part}.{asset_part}"

    def _dataset_urn(self, asset: dict[str, Any]) -> str:
        raw_name = asset.get("name") or asset.get("asset_id") or "unknown_dataset"
        safe_name = self._slug(raw_name)

        try:
            return builder.make_dataset_urn(
                platform=self.default_platform,
                name=safe_name,
                env=self.datahub_env,
            )
        except TypeError:
            return builder.make_dataset_urn(
                self.default_platform,
                safe_name,
                self.datahub_env,
            )

    @staticmethod
    def _normalize(value: Any) -> str:
        if value is None:
            return ""
        return str(value).strip().lower()

    @staticmethod
    def _slug(value: Any) -> str:
        text = str(value or "").strip().lower()
        text = re.sub(r"[^a-zA-Z0-9_.-]+", "_", text)
        text = re.sub(r"_+", "_", text)
        return text.strip("_") or "unknown"

    @staticmethod
    def _safe_create_aspect(aspect_class: Any, **kwargs: Any) -> Any:
        """
        DataHub aspect constructors can slightly change across versions.
        This keeps the POC tolerant by retrying without optional fields.
        """
        try:
            return aspect_class(**kwargs)
        except TypeError:
            reduced = {
                key: value
                for key, value in kwargs.items()
                if key not in {"customProperties"}
            }
            return aspect_class(**reduced)