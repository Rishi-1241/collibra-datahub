import argparse
from pathlib import Path

from config import get_settings
from collibra_client import CollibraClient
from raw_store import save_json, load_json
from stitcher import Stitcher
from mapper import DataHubMapper
from datahub_loader import DataHubLoader


RAW_DIR = Path("output/raw")
STITCHED_DIR = Path("output/stitched")

COMMUNITIES_FILE = RAW_DIR / "communities.json"
DOMAINS_FILE = RAW_DIR / "domains.json"
ASSETS_FILE = RAW_DIR / "assets.json"
GLOSSARY_ASSETS_FILE = RAW_DIR / "glossary_assets.json"
ATTRIBUTES_FILE = RAW_DIR / "attributes.json"
DATA_DICTIONARY_FILE = RAW_DIR / "data_dictionary_attributes.json"
RELATIONS_FILE = RAW_DIR / "relations.json"
STITCHED_FILE = STITCHED_DIR / "stitched_assets.json"


def extract(limit_assets: int | None = None) -> None:
    settings = get_settings()

    client = CollibraClient(
        base_url=settings.collibra_base_url,
        username=settings.collibra_username,
        password=settings.collibra_password,
        page_size=settings.collibra_page_size,
        verify_ssl=settings.collibra_verify_ssl,
    )

    communities = client.get_communities()
    domains = client.get_domains()
    assets = client.get_assets(max_items=limit_assets)
    glossary_assets = client.get_glossary_assets(max_items=limit_assets)

    all_assets_for_ids = assets + [
        a for a in glossary_assets
        if (a.get("id") or a.get("uuid") or a.get("resourceId"))
        not in {x.get("id") or x.get("uuid") or x.get("resourceId") for x in assets}
    ]

    asset_ids = [
        asset.get("id") or asset.get("uuid") or asset.get("resourceId")
        for asset in all_assets_for_ids
    ]
    asset_ids = [str(asset_id) for asset_id in asset_ids if asset_id]

    attributes = client.get_attributes(asset_ids=asset_ids)
    data_dictionary_attributes = client.get_data_dictionary_attributes(asset_ids=asset_ids)
    relations = client.get_relations(source_asset_ids=asset_ids)

    save_json(COMMUNITIES_FILE, communities)
    save_json(DOMAINS_FILE, domains)
    save_json(ASSETS_FILE, assets)
    save_json(GLOSSARY_ASSETS_FILE, glossary_assets)
    save_json(ATTRIBUTES_FILE, attributes)
    save_json(DATA_DICTIONARY_FILE, data_dictionary_attributes)
    save_json(RELATIONS_FILE, relations)


def stitch() -> None:
    communities = load_json(COMMUNITIES_FILE)
    domains = load_json(DOMAINS_FILE)
    assets = load_json(ASSETS_FILE)
    glossary_assets = load_json(GLOSSARY_ASSETS_FILE)
    attributes = load_json(ATTRIBUTES_FILE)
    data_dictionary_attributes = load_json(DATA_DICTIONARY_FILE)
    relations = load_json(RELATIONS_FILE)

    stitcher = Stitcher()
    stitched_assets = stitcher.stitch(
        domains_raw=domains,
        communities_raw=communities,
        assets_raw=assets,
        glossary_assets_raw=glossary_assets,
        attributes_raw=attributes,
        data_dictionary_attributes_raw=data_dictionary_attributes,
        relations_raw=relations,
    )

    save_json(STITCHED_FILE, stitched_assets)


def load(dry_run: bool = False, skip_datahub_test: bool = False) -> None:
    settings = get_settings()

    stitched_assets = load_json(STITCHED_FILE)

    mapper = DataHubMapper(
        datahub_env=settings.datahub_env,
        default_platform=settings.default_data_platform,
    )

    mcps = mapper.to_mcps(stitched_assets)

    loader = DataHubLoader(
        gms_url=settings.datahub_gms_url,
        token=settings.datahub_token,
    )

    if not dry_run and not skip_datahub_test:
        loader.test_connection()

    loader.emit(mcps, dry_run=dry_run)


def run_all(
    dry_run: bool = False,
    limit_assets: int | None = None,
    skip_datahub_test: bool = False,
) -> None:
    extract(limit_assets=limit_assets)
    stitch()
    load(dry_run=dry_run, skip_datahub_test=skip_datahub_test)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="POC migration from Collibra to DataHub"
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    extract_parser = subparsers.add_parser("extract")
    extract_parser.add_argument("--limit-assets", type=int, default=None)

    subparsers.add_parser("stitch")

    load_parser = subparsers.add_parser("load")
    load_parser.add_argument("--dry-run", action="store_true")
    load_parser.add_argument("--skip-datahub-test", action="store_true")

    run_all_parser = subparsers.add_parser("run-all")
    run_all_parser.add_argument("--dry-run", action="store_true")
    run_all_parser.add_argument("--limit-assets", type=int, default=None)
    run_all_parser.add_argument("--skip-datahub-test", action="store_true")

    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if args.command == "extract":
        extract(limit_assets=args.limit_assets)

    elif args.command == "stitch":
        stitch()

    elif args.command == "load":
        load(
            dry_run=args.dry_run,
            skip_datahub_test=args.skip_datahub_test,
        )

    elif args.command == "run-all":
        run_all(
            dry_run=args.dry_run,
            limit_assets=args.limit_assets,
            skip_datahub_test=args.skip_datahub_test,
        )

    else:
        raise ValueError(f"Unsupported command: {args.command}")


if __name__ == "__main__":
    main()