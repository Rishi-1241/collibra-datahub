from typing import Any
from models import (
    CollibraCommunity,
    CollibraDomain,
    CollibraAsset,
    CollibraAttribute,
    CollibraRelation,
    StitchedAsset,
)


class Stitcher:
    GLOSSARY_TYPE_IDS = {"glossary", "business glossary", "glossaryterm", "business term", "term"}

    def stitch(
        self,
        domains_raw: list[dict[str, Any]],
        communities_raw: list[dict[str, Any]],
        assets_raw: list[dict[str, Any]],
        glossary_assets_raw: list[dict[str, Any]],
        attributes_raw: list[dict[str, Any]],
        data_dictionary_attributes_raw: list[dict[str, Any]],
        relations_raw: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        communities = self._parse_communities(communities_raw)
        domains = self._parse_domains(domains_raw)

        glossary_assets = self._parse_assets(glossary_assets_raw)
        regular_assets = self._parse_assets(assets_raw)
        all_assets = regular_assets + [
            a for a in glossary_assets if a.id not in {x.id for x in regular_assets}
        ]
        glossary_ids = {a.id for a in glossary_assets}

        attributes = self._parse_attributes(attributes_raw)
        dd_attributes = self._parse_attributes(data_dictionary_attributes_raw)
        relations = self._parse_relations(relations_raw)

        community_by_id = {c.id: c for c in communities}
        domain_by_id = {d.id: d for d in domains}
        asset_by_id = {a.id: a for a in all_assets}

        attributes_by_asset_id: dict[str, list[CollibraAttribute]] = {}
        for attribute in attributes:
            if not attribute.asset_id:
                continue
            attributes_by_asset_id.setdefault(attribute.asset_id, []).append(attribute)

        dd_attrs_by_asset_id: dict[str, list[CollibraAttribute]] = {}
        for attribute in dd_attributes:
            if not attribute.asset_id:
                continue
            dd_attrs_by_asset_id.setdefault(attribute.asset_id, []).append(attribute)

        outgoing_by_asset_id: dict[str, list[CollibraRelation]] = {}
        incoming_by_asset_id: dict[str, list[CollibraRelation]] = {}

        for relation in relations:
            if relation.source_asset_id:
                outgoing_by_asset_id.setdefault(relation.source_asset_id, []).append(relation)
            if relation.target_asset_id:
                incoming_by_asset_id.setdefault(relation.target_asset_id, []).append(relation)

        stitched_assets: list[dict[str, Any]] = []

        for asset in all_assets:
            domain = domain_by_id.get(asset.domain_id or "")
            community_id = domain.community_id if domain else None
            community = community_by_id.get(community_id or "") if community_id else None

            is_glossary = (
                asset.id in glossary_ids
                or str(asset.asset_type or "").strip().lower() in self.GLOSSARY_TYPE_IDS
            )

            stitched = StitchedAsset(
                asset_id=asset.id,
                name=asset.name,
                asset_type=asset.asset_type,
                status=asset.status,
                is_glossary=is_glossary,
                domain_id=asset.domain_id,
                domain_name=asset.domain_name or (domain.name if domain else None),
                domain_type=domain.type_name if domain else None,
                community_id=community_id,
                community_name=community.name if community else None,
                attributes=[
                    attribute.model_dump()
                    for attribute in attributes_by_asset_id.get(asset.id, [])
                ],
                data_dictionary_attributes=[
                    attribute.model_dump()
                    for attribute in dd_attrs_by_asset_id.get(asset.id, [])
                ],
                outgoing_relations=[
                    self._relation_to_dict(relation, asset_by_id)
                    for relation in outgoing_by_asset_id.get(asset.id, [])
                ],
                incoming_relations=[
                    self._relation_to_dict(relation, asset_by_id)
                    for relation in incoming_by_asset_id.get(asset.id, [])
                ],
                raw_asset=asset.raw,
            )

            stitched_assets.append(stitched.model_dump())

        print(f"Stitched assets: {len(stitched_assets)} ({sum(1 for a in stitched_assets if a.get('is_glossary'))} glossary)")
        return stitched_assets

    @staticmethod
    def _parse_communities(communities_raw: list[dict[str, Any]]) -> list[CollibraCommunity]:
        parsed: list[CollibraCommunity] = []

        for raw in communities_raw:
            try:
                parsed.append(CollibraCommunity.from_raw(raw))
            except Exception as exc:
                print(f"Warning: skipped community due to parse error: {exc}")

        return parsed

    @staticmethod
    def _parse_domains(domains_raw: list[dict[str, Any]]) -> list[CollibraDomain]:
        parsed: list[CollibraDomain] = []

        for raw in domains_raw:
            try:
                parsed.append(CollibraDomain.from_raw(raw))
            except Exception as exc:
                print(f"Warning: skipped domain due to parse error: {exc}")

        return parsed

    @staticmethod
    def _parse_assets(assets_raw: list[dict[str, Any]]) -> list[CollibraAsset]:
        parsed: list[CollibraAsset] = []

        for raw in assets_raw:
            try:
                parsed.append(CollibraAsset.from_raw(raw))
            except Exception as exc:
                print(f"Warning: skipped asset due to parse error: {exc}")

        return parsed

    @staticmethod
    def _parse_attributes(attributes_raw: list[dict[str, Any]]) -> list[CollibraAttribute]:
        parsed: list[CollibraAttribute] = []

        for raw in attributes_raw:
            try:
                parsed.append(CollibraAttribute.from_raw(raw))
            except Exception as exc:
                print(f"Warning: skipped attribute due to parse error: {exc}")

        return parsed

    @staticmethod
    def _parse_relations(relations_raw: list[dict[str, Any]]) -> list[CollibraRelation]:
        parsed: list[CollibraRelation] = []

        for raw in relations_raw:
            try:
                parsed.append(CollibraRelation.from_raw(raw))
            except Exception as exc:
                print(f"Warning: skipped relation due to parse error: {exc}")

        return parsed

    @staticmethod
    def _relation_to_dict(
        relation: CollibraRelation,
        asset_by_id: dict[str, CollibraAsset],
    ) -> dict[str, Any]:
        source = asset_by_id.get(relation.source_asset_id or "")
        target = asset_by_id.get(relation.target_asset_id or "")

        return {
            "id": relation.id,
            "relation_type": relation.relation_type,
            "source_asset_id": relation.source_asset_id,
            "source_asset_name": relation.source_asset_name or (source.name if source else None),
            "source_asset_type": source.asset_type if source else None,
            "target_asset_id": relation.target_asset_id,
            "target_asset_name": relation.target_asset_name or (target.name if target else None),
            "target_asset_type": target.asset_type if target else None,
            "raw": relation.raw,
        }