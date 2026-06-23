from typing import Any
from pydantic import BaseModel, Field, ConfigDict


def get_nested(raw: dict[str, Any], *paths: str) -> Any:
    """
    Try multiple dot paths and return the first found value.
    Example: get_nested(raw, "domain.id", "domainId")
    """
    for path in paths:
        current: Any = raw
        found = True

        for part in path.split("."):
            if isinstance(current, dict) and part in current:
                current = current[part]
            else:
                found = False
                break

        if found and current is not None:
            return current

    return None


def ref_id(value: Any) -> str | None:
    """
    Collibra APIs sometimes return:
    - "abc-id"
    - {"id": "abc-id", "name": "..."}
    - {"resourceId": "..."}
    """
    if value is None:
        return None

    if isinstance(value, str):
        return value

    if isinstance(value, dict):
        return (
            value.get("id")
            or value.get("resourceId")
            or value.get("uuid")
            or value.get("value")
        )

    return str(value)


def ref_name(value: Any) -> str | None:
    if value is None:
        return None

    if isinstance(value, str):
        return value

    if isinstance(value, dict):
        return value.get("name") or value.get("displayName") or value.get("publicId")

    return str(value)


def clean_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


class CollibraCommunity(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    name: str | None = None
    description: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def from_raw(cls, raw: dict[str, Any]) -> "CollibraCommunity":
        community_id = clean_str(get_nested(raw, "id", "uuid", "resourceId"))
        if not community_id:
            raise ValueError(f"Community missing id: {raw}")

        return cls(
            id=community_id,
            name=clean_str(get_nested(raw, "name", "displayName")),
            description=clean_str(get_nested(raw, "description")),
            raw=raw,
        )


class CollibraDomain(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    name: str | None = None
    type_name: str | None = None
    community_id: str | None = None
    community_name: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def from_raw(cls, raw: dict[str, Any]) -> "CollibraDomain":
        domain_id = clean_str(get_nested(raw, "id", "uuid", "resourceId"))
        if not domain_id:
            raise ValueError(f"Domain missing id: {raw}")

        domain_type = get_nested(raw, "type", "domainType")
        community = get_nested(raw, "community")

        return cls(
            id=domain_id,
            name=clean_str(get_nested(raw, "name", "displayName")),
            type_name=clean_str(ref_name(domain_type)),
            community_id=clean_str(ref_id(community) or get_nested(raw, "communityId", "community.id")),
            community_name=clean_str(ref_name(community) or get_nested(raw, "community.name")),
            raw=raw,
        )


class CollibraAsset(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    name: str | None = None
    asset_type: str | None = None
    domain_id: str | None = None
    domain_name: str | None = None
    status: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def from_raw(cls, raw: dict[str, Any]) -> "CollibraAsset":
        asset_id = clean_str(get_nested(raw, "id", "uuid", "resourceId"))
        if not asset_id:
            raise ValueError(f"Asset missing id: {raw}")

        asset_type = get_nested(raw, "type", "assetType")
        domain = get_nested(raw, "domain")
        status = get_nested(raw, "status")

        return cls(
            id=asset_id,
            name=clean_str(get_nested(raw, "name", "displayName")),
            asset_type=clean_str(ref_name(asset_type) or get_nested(raw, "type.name", "assetType.name")),
            domain_id=clean_str(ref_id(domain) or get_nested(raw, "domainId")),
            domain_name=clean_str(ref_name(domain)),
            status=clean_str(ref_name(status) or status),
            raw=raw,
        )


class CollibraAttribute(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str | None = None
    asset_id: str | None = None
    attribute_type: str | None = None
    value: Any = None
    raw: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def from_raw(cls, raw: dict[str, Any]) -> "CollibraAttribute":
        attr_type = get_nested(raw, "type", "attributeType")
        asset = get_nested(raw, "asset")

        return cls(
            id=clean_str(get_nested(raw, "id", "uuid", "resourceId")),
            asset_id=clean_str(ref_id(asset) or get_nested(raw, "assetId")),
            attribute_type=clean_str(ref_name(attr_type) or get_nested(raw, "type.name", "attributeType.name")),
            value=get_nested(raw, "value", "values", "stringValue"),
            raw=raw,
        )


class CollibraRelation(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str | None = None
    source_asset_id: str | None = None
    source_asset_name: str | None = None
    target_asset_id: str | None = None
    target_asset_name: str | None = None
    relation_type: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def from_raw(cls, raw: dict[str, Any]) -> "CollibraRelation":
        source = (
            get_nested(raw, "source")
            or get_nested(raw, "sourceAsset")
            or get_nested(raw, "sourceAssetReference")
        )
        target = (
            get_nested(raw, "target")
            or get_nested(raw, "targetAsset")
            or get_nested(raw, "targetAssetReference")
        )
        rel_type = get_nested(raw, "type", "relationType")

        return cls(
            id=clean_str(get_nested(raw, "id", "uuid", "resourceId")),
            source_asset_id=clean_str(
                ref_id(source)
                or get_nested(raw, "sourceId", "sourceAssetId")
            ),
            source_asset_name=clean_str(ref_name(source)),
            target_asset_id=clean_str(
                ref_id(target)
                or get_nested(raw, "targetId", "targetAssetId")
            ),
            target_asset_name=clean_str(ref_name(target)),
            relation_type=clean_str(
                ref_name(rel_type)
                or get_nested(raw, "type.name", "relationType.name")
            ),
            raw=raw,
        )


class StitchedAsset(BaseModel):
    model_config = ConfigDict(extra="allow")

    asset_id: str
    name: str | None = None
    asset_type: str | None = None
    status: str | None = None
    is_glossary: bool = False

    domain_id: str | None = None
    domain_name: str | None = None
    domain_type: str | None = None

    community_id: str | None = None
    community_name: str | None = None

    attributes: list[dict[str, Any]] = Field(default_factory=list)
    data_dictionary_attributes: list[dict[str, Any]] = Field(default_factory=list)
    outgoing_relations: list[dict[str, Any]] = Field(default_factory=list)
    incoming_relations: list[dict[str, Any]] = Field(default_factory=list)

    raw_asset: dict[str, Any] = Field(default_factory=dict)