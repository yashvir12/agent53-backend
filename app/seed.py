import json
import uuid
from typing import NotRequired, TypedDict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.hosted_zone import HostedZone, HostedZoneTag, HostedZoneVpc
from app.models.record_set import RecordSet, RecordValue
from app.models.user import User
from app.security import format_utc, hash_password, utc_now


class _SeedRecord(TypedDict):
    name: str
    rtype: str
    values: list[str]
    ttl: int | None
    routing_policy: NotRequired[str]
    set_identifier: NotRequired[str]
    routing_config: NotRequired[dict[str, object] | None]
    is_alias: NotRequired[int]
    alias_target: NotRequired[str | None]
    alias_hosted_zone_id: NotRequired[str | None]
    evaluate_target_health: NotRequired[int]


def _add_record(
    db: Session,
    *,
    zone_id: str,
    name: str,
    rtype: str,
    values: list[str],
    ttl: int | None = 300,
    routing_policy: str = "simple",
    set_identifier: str = "",
    routing_config: dict[str, object] | None = None,
    is_alias: int = 0,
    alias_target: str | None = None,
    alias_hosted_zone_id: str | None = None,
    evaluate_target_health: int = 0,
    is_system: int = 0,
    now_iso: str,
) -> None:
    record_id = uuid.uuid4().hex
    record = RecordSet(
        id=record_id,
        zone_id=zone_id,
        name=name,
        type=rtype,
        ttl=None if is_alias else ttl,
        routing_policy=routing_policy,
        set_identifier=set_identifier,
        routing_config=json.dumps(routing_config) if routing_config is not None else None,
        is_alias=is_alias,
        alias_target=alias_target,
        alias_hosted_zone_id=alias_hosted_zone_id,
        evaluate_target_health=evaluate_target_health,
        is_system=is_system,
        created_at=now_iso,
        updated_at=now_iso,
    )
    db.add(record)
    for pos, val in enumerate(values):
        db.add(RecordValue(record_set_id=record_id, position=pos, value=val))


def _add_system_ns_soa(db: Session, zone_id: str, zone_name: str, now_iso: str) -> None:
    ns_servers = [
        "ns-101.awsdns-12.com.",
        "ns-642.awsdns-16.net.",
        "ns-1284.awsdns-32.org.",
        "ns-1926.awsdns-48.co.uk.",
    ]
    _add_record(
        db,
        zone_id=zone_id,
        name=zone_name,
        rtype="NS",
        values=ns_servers,
        ttl=172800,
        is_system=1,
        now_iso=now_iso,
    )
    _add_record(
        db,
        zone_id=zone_id,
        name=zone_name,
        rtype="SOA",
        values=[f"{ns_servers[0]} awsdns-hostmaster.amazon.com. 1 7200 900 1209600 86400"],
        ttl=900,
        is_system=1,
        now_iso=now_iso,
    )


def seed_demo(db: Session) -> None:
    """Seed demo user, hosted zones, and DNS records if the database has no users."""
    existing_user = db.scalars(select(User.id).limit(1)).first()
    if existing_user is not None:
        return

    now_iso = format_utc(utc_now())

    admin = User(
        account_id="123456789012",
        account_alias="demo-account",
        username="admin",
        password_hash=hash_password(settings.DEMO_PASSWORD),
        display_name="admin",
        created_at=now_iso,
    )
    db.add(admin)
    db.flush()

    # 1. Public zone: example.com. (~40 varied records)
    example_zone = HostedZone(
        id="Z0123456789EXA",
        owner_id=admin.id,
        name="example.com.",
        is_private=0,
        comment="Primary production domain",
        created_by="Route 53",
        created_at=now_iso,
        updated_at=now_iso,
    )
    db.add(example_zone)
    db.add(HostedZoneTag(zone_id=example_zone.id, key="Environment", value="production"))
    db.add(HostedZoneTag(zone_id=example_zone.id, key="Team", value="platform"))
    _add_system_ns_soa(db, example_zone.id, example_zone.name, now_iso)

    example_records: list[_SeedRecord] = [
        {
            "name": "example.com.",
            "rtype": "A",
            "values": ["192.0.2.10", "192.0.2.11", "192.0.2.12"],
            "ttl": 300,
        },
        {
            "name": "example.com.",
            "rtype": "AAAA",
            "values": ["2001:db8::10", "2001:db8::11"],
            "ttl": 300,
        },
        {
            "name": "example.com.",
            "rtype": "MX",
            "values": ["10 mail1.example.com.", "20 mail2.example.com."],
            "ttl": 3600,
        },
        {
            "name": "example.com.",
            "rtype": "TXT",
            "values": [
                '"v=spf1 include:_spf.example.com ~all"',
                '"google-site-verification=demo-token-123456"',
            ],
            "ttl": 300,
        },
        {
            "name": "example.com.",
            "rtype": "CAA",
            "values": ['0 issue "letsencrypt.org"', '0 iodef "mailto:security@example.com"'],
            "ttl": 3600,
        },
        {"name": "www.example.com.", "rtype": "CNAME", "values": ["example.com."], "ttl": 300},
        {
            "name": "blog.example.com.",
            "rtype": "CNAME",
            "values": ["ghost.example.net."],
            "ttl": 300,
        },
        {
            "name": "cdn.example.com.",
            "rtype": "CNAME",
            "values": ["d111111abcdef8.cloudfront.net."],
            "ttl": 300,
        },
        {
            "name": "_dmarc.example.com.",
            "rtype": "TXT",
            "values": ['"v=DMARC1; p=quarantine; rua=mailto:dmarc@example.com"'],
            "ttl": 3600,
        },
        {
            "name": "_sip._tcp.example.com.",
            "rtype": "SRV",
            "values": ["10 60 5060 sip1.example.com.", "20 40 5060 sip2.example.com."],
            "ttl": 300,
        },
        {"name": "*.apps.example.com.", "rtype": "A", "values": ["192.0.2.50"], "ttl": 60},
        {"name": "mail1.example.com.", "rtype": "A", "values": ["192.0.2.21"], "ttl": 3600},
        {"name": "mail2.example.com.", "rtype": "A", "values": ["192.0.2.22"], "ttl": 3600},
        {"name": "sip1.example.com.", "rtype": "A", "values": ["192.0.2.31"], "ttl": 300},
        {"name": "sip2.example.com.", "rtype": "A", "values": ["192.0.2.32"], "ttl": 300},
        {
            "name": "api.example.com.",
            "rtype": "A",
            "values": ["192.0.2.40"],
            "ttl": 60,
            "routing_policy": "weighted",
            "set_identifier": "api-v1",
            "routing_config": {"weight": 80},
        },
        {
            "name": "api.example.com.",
            "rtype": "A",
            "values": ["192.0.2.41"],
            "ttl": 60,
            "routing_policy": "weighted",
            "set_identifier": "api-v2",
            "routing_config": {"weight": 20},
        },
        {
            "name": "edge.example.com.",
            "rtype": "A",
            "values": [],
            "ttl": None,
            "is_alias": 1,
            "alias_target": "d111111abcdef8.cloudfront.net.",
            "alias_hosted_zone_id": "Z2FDTNDATAQYW2",
            "evaluate_target_health": 0,
        },
        {"name": "docs.example.com.", "rtype": "A", "values": ["192.0.2.60"], "ttl": 300},
        {
            "name": "status.example.com.",
            "rtype": "CNAME",
            "values": ["statuspage.example.org."],
            "ttl": 300,
        },
        {"name": "auth.example.com.", "rtype": "A", "values": ["192.0.2.61"], "ttl": 300},
        {"name": "auth.example.com.", "rtype": "AAAA", "values": ["2001:db8::61"], "ttl": 300},
        {
            "name": "assets.example.com.",
            "rtype": "CNAME",
            "values": ["cdn.example.com."],
            "ttl": 300,
        },
        {"name": "metrics.example.com.", "rtype": "A", "values": ["192.0.2.62"], "ttl": 300},
        {
            "name": "grafana.example.com.",
            "rtype": "CNAME",
            "values": ["metrics.example.com."],
            "ttl": 300,
        },
        {"name": "staging.example.com.", "rtype": "A", "values": ["198.51.100.10"], "ttl": 60},
        {"name": "dev.example.com.", "rtype": "A", "values": ["198.51.100.11"], "ttl": 60},
        {"name": "qa.example.com.", "rtype": "A", "values": ["198.51.100.12"], "ttl": 60},
        {"name": "sandbox.example.com.", "rtype": "A", "values": ["198.51.100.13"], "ttl": 60},
        {"name": "webhook.example.com.", "rtype": "A", "values": ["192.0.2.70"], "ttl": 300},
        {"name": "smtp.example.com.", "rtype": "A", "values": ["192.0.2.71"], "ttl": 3600},
        {"name": "imap.example.com.", "rtype": "A", "values": ["192.0.2.72"], "ttl": 3600},
        {"name": "pop.example.com.", "rtype": "A", "values": ["192.0.2.73"], "ttl": 3600},
        {
            "name": "ns1.sub.example.com.",
            "rtype": "A",
            "values": ["192.0.2.80"],
            "ttl": 3600,
        },
        {
            "name": "sub.example.com.",
            "rtype": "NS",
            "values": ["ns1.sub.example.com."],
            "ttl": 172800,
        },
        {
            "name": "10.2.0.192.in-addr.arpa.example.com.",
            "rtype": "PTR",
            "values": ["web10.example.com."],
            "ttl": 3600,
        },
        {
            "name": "_acme-challenge.example.com.",
            "rtype": "TXT",
            "values": ['"acme-validation-placeholder"'],
            "ttl": 60,
        },
        {
            "name": "vpn.example.com.",
            "rtype": "A",
            "values": ["192.0.2.90"],
            "ttl": 300,
        },
    ]

    for rec in example_records:
        _add_record(
            db,
            zone_id=example_zone.id,
            name=rec["name"],
            rtype=rec["rtype"],
            values=rec["values"],
            ttl=rec["ttl"],
            routing_policy=rec.get("routing_policy", "simple"),
            set_identifier=rec.get("set_identifier", ""),
            routing_config=rec.get("routing_config"),
            is_alias=rec.get("is_alias", 0),
            alias_target=rec.get("alias_target"),
            alias_hosted_zone_id=rec.get("alias_hosted_zone_id"),
            evaluate_target_health=rec.get("evaluate_target_health", 0),
            now_iso=now_iso,
        )

    # 2. Private zone: internal.example.local.
    private_zone = HostedZone(
        id="Z0123456789INT",
        owner_id=admin.id,
        name="internal.example.local.",
        is_private=1,
        comment="Private VPC service discovery",
        created_by="Route 53",
        created_at=now_iso,
        updated_at=now_iso,
    )
    db.add(private_zone)
    db.add(
        HostedZoneVpc(
            zone_id=private_zone.id,
            vpc_id="vpc-0a1b2c3d4e5f60001",
            region="us-east-1",
        )
    )
    _add_system_ns_soa(db, private_zone.id, private_zone.name, now_iso)
    for host, ip in [
        ("db.internal.example.local.", "10.0.10.10"),
        ("redis.internal.example.local.", "10.0.10.20"),
        ("api.internal.example.local.", "10.0.20.10"),
    ]:
        _add_record(
            db,
            zone_id=private_zone.id,
            name=host,
            rtype="A",
            values=[ip],
            ttl=60,
            now_iso=now_iso,
        )

    # 3. Large public zone: big.example.org. (system NS + SOA + 150 A records)
    big_zone = HostedZone(
        id="Z0123456789BIG",
        owner_id=admin.id,
        name="big.example.org.",
        is_private=0,
        comment="Large zone for pagination and search testing",
        created_by="Route 53",
        created_at=now_iso,
        updated_at=now_iso,
    )
    db.add(big_zone)
    _add_system_ns_soa(db, big_zone.id, big_zone.name, now_iso)
    for idx in range(1, 151):
        _add_record(
            db,
            zone_id=big_zone.id,
            name=f"record{idx:03d}.big.example.org.",
            rtype="A",
            values=[f"192.0.2.{(idx % 250) + 1}"],
            ttl=300,
            now_iso=now_iso,
        )

    db.commit()
