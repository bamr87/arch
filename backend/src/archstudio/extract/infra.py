"""Extractors for what runs where: Compose, Kubernetes, Terraform and GitHub Actions."""

from __future__ import annotations

import json
import re
from pathlib import PurePosixPath
from typing import Any

import hcl2
from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from .common import SCHEMES, Builder, kind_of_use, role, safe_env


def yaml_documents(b: Builder, path: str) -> list[dict[str, Any]]:
    text = b.tree.read(path)
    if "{{" in text and "}}" in text and ".github/" not in path:
        b.warn(f"{path}: skipped, it is a template and has to be rendered first")
        return []
    y = YAML(typ="safe", pure=True)
    y.allow_duplicate_keys = True
    try:
        return [d for d in y.load_all(text) if isinstance(d, dict)]
    except (YAMLError, ValueError) as e:
        b.warn(f"{path}: not readable as YAML ({type(e).__name__})")
        return []


def link_by_env(b: Builder, source: str, env: dict[str, Any], hosts: dict[str, str]) -> None:
    """A setting that names another service's host is a relation to it."""
    for value in env.values():
        text = "" if value is None else str(value)
        for scheme, host in re.findall(r"([a-z][a-z0-9+]*)://(?:[^/\s@]*@)?([a-z0-9][a-z0-9_.-]*)", text, re.I):
            if target := hosts.get(host) or hosts.get(host.split(".")[0]):
                kind = kind_of_use(b.elements[target])
                b.relate(source, target, kind, technology=SCHEMES.get(scheme.lower().split("+")[0], ""))
        if text in hosts:
            b.relate(source, hosts[text], kind_of_use(b.elements[hosts[text]]))


# --------------------------------------------------------------------------- Compose


def compose(b: Builder) -> None:
    built: dict[str, dict[str, bool]] = {}
    for path in b.sources("docker-compose*.y*ml", "compose*.y*ml"):
        with b.reading(path):
            for document in yaml_documents(b, path):
                _compose_file(b, path, document, built)

    # One image often runs as a web process, a worker and a migration. The code belongs to the one that
    # serves: not a job or a worker, not behind a profile, and with a port.
    for folder, ids in built.items():

        def rank(id: str, optional: dict[str, bool] = ids) -> tuple[bool, bool, bool]:
            e = b.elements[id]
            return e.type in ("job", "worker"), optional[id], e.port is None

        b.folders.setdefault(folder, min(ids, key=rank))


def _compose_file(b: Builder, path: str, document: dict[str, Any], built: dict[str, dict[str, bool]]) -> None:
    """Add a file's services. `built` collects who is built from which folder, and whether a profile hides it."""
    services = document.get("services")
    if not isinstance(services, dict):
        return
    services = {str(name): spec for name, spec in services.items()}
    ids: dict[str, str] = {}
    envs: dict[str, dict[str, Any]] = {}
    base = PurePosixPath(path).parent
    for name, spec in services.items():
        if not isinstance(spec, dict):
            continue
        image = _default(str(spec.get("image") or ""))
        kind, technology = role(name, "" if spec.get("build") else image)
        env = spec.get("environment") or {}
        if isinstance(env, list):
            env = dict(x.split("=", 1) if "=" in x else (x, None) for x in map(str, env))
        envs[name] = env
        deploy = spec.get("deploy") if isinstance(spec.get("deploy"), dict) else {}
        ids[name] = b.element(
            name,
            kind="container",
            type=kind,
            technology=technology,
            image=image,
            port=_container_port(spec),
            replicas=_default(str((deploy or {}).get("replicas"))),
            env=safe_env(env),
            source=path,
        )
        build = spec.get("build")
        context = build.get("context", ".") if isinstance(build, dict) else build
        if isinstance(context, str) and "://" not in context:
            folder = str(base / context)
            folder = "." if folder in (".", "") else str(PurePosixPath(folder))
            dockerfile = str(build.get("dockerfile") or "") if isinstance(build, dict) else ""
            inner = str(PurePosixPath(folder) / PurePosixPath(dockerfile).parent) if dockerfile else folder
            users = built.setdefault(inner, {})
            users[ids[name]] = users.get(ids[name], True) and bool(spec.get("profiles"))
    for name, spec in services.items():
        if name not in ids:
            continue
        needs = spec.get("depends_on") or []
        for target in map(str, [needs] if isinstance(needs, str) else needs):
            if target in ids:
                b.relate(ids[name], ids[target], kind_of_use(b.elements[ids[target]]), source=path)
        link_by_env(b, ids[name], envs[name], ids)


def _default(text: str) -> str:
    """`${IMAGE:-postgres:18}` means `postgres:18` until someone overrides it."""
    return re.sub(r"\$\{[^}:]+:?-([^}]*)\}", r"\1", text)


def _container_port(spec: dict[str, Any]) -> int | None:
    for p in [*(spec.get("ports") or []), *(spec.get("expose") or [])]:
        target = p.get("target") if isinstance(p, dict) else _default(str(p)).split("/")[0].rsplit(":", 1)[-1]
        if str(target).isdigit():
            return int(str(target))
    return None


# --------------------------------------------------------------------------- Kubernetes

WORKLOADS = {"Deployment", "StatefulSet", "DaemonSet", "Job", "CronJob"}


def kubernetes(b: Builder) -> None:
    found: list[tuple[str, dict[str, Any]]] = []
    for path in b.sources("*.yaml", "*.yml"):
        text = b.tree.read(path)
        if re.search(r"^apiVersion:", text, re.M) and re.search(r"^kind:", text, re.M):
            found += [(path, d) for d in yaml_documents(b, path) if isinstance(d.get("metadata"), dict)]
    hosts: dict[str, str] = {}
    labels: list[tuple[dict[str, Any], str]] = []
    envs: list[tuple[str, dict[str, Any]]] = []
    for path, d in found:
        if d.get("kind") not in WORKLOADS:
            continue
        with b.reading(path):
            name = str(d["metadata"].get("name") or "workload")
            spec = d.get("spec") or {}
            if d["kind"] == "CronJob":
                spec = (spec.get("jobTemplate") or {}).get("spec") or {}
            template = spec.get("template") or {}
            containers = (template.get("spec") or {}).get("containers") or [{}]
            main = containers[0]
            image = str(main.get("image", ""))
            kind, technology = role(name, image)
            env = {
                e["name"]: e.get("value", f"${{{e['name']}}}") if "valueFrom" not in e else f"${{{e['name']}}}"
                for e in main.get("env") or []
                if "name" in e
            }
            ports = main.get("ports") or []
            port = ports[0].get("containerPort") if ports else None
            namespace = str(d["metadata"].get("namespace") or "default")
            place = b.element(f"ns-{namespace}", kind="node", type="namespace", name=namespace, technology="Kubernetes")
            id = b.element(
                name,
                kind="container",
                type="job" if d["kind"] in ("Job", "CronJob") else kind,
                technology=technology,
                image=image,
                port=port,
                replicas=spec.get("replicas"),
                env=safe_env(env),
                runs_on=[place],
                source=path,
            )
            hosts[name] = id
            labels.append((dict((template.get("metadata") or {}).get("labels") or {}), id))
            envs.append((id, env))
    for path, d in found:
        if d.get("kind") == "Service":
            with b.reading(path):
                selector = (d.get("spec") or {}).get("selector") or {}
                for have, id in labels:
                    if selector and selector.items() <= have.items():
                        hosts[str(d["metadata"].get("name"))] = id
    for path, d in found:
        if d.get("kind") == "Ingress":
            name = str(d["metadata"].get("name") or "ingress")
            gateway = b.element(name, kind="container", type="gateway", technology="Ingress", zone="dmz", source=path)
            for service in re.findall(r'"service": \{"name": "([^"]+)"', json.dumps(d.get("spec") or {})):
                if service in hosts:
                    b.relate(gateway, hosts[service], "calls", technology="HTTP", source=path)
    for id, env in envs:
        link_by_env(b, id, env, hosts)


# --------------------------------------------------------------------------- Terraform / OpenTofu

# prefix of the resource type -> kind, type, technology. First match wins.
RESOURCES: tuple[tuple[str, str, str, str], ...] = (
    ("aws_vpc", "node", "network", "AWS VPC"),
    ("aws_ecs_cluster", "node", "cluster", "Amazon ECS"),
    ("aws_eks_cluster", "node", "cluster", "Amazon EKS"),
    ("google_compute_network", "node", "network", "Google VPC"),
    ("google_container_cluster", "node", "cluster", "GKE"),
    ("azurerm_resource_group", "node", "region", "Azure resource group"),
    ("azurerm_virtual_network", "node", "network", "Azure VNet"),
    ("azurerm_kubernetes_cluster", "node", "cluster", "AKS"),
    ("azurerm_container_app_environment", "node", "cluster", "Container Apps"),
    ("aws_ecs_service", "container", "service", "Amazon ECS"),
    ("aws_apprunner_service", "container", "service", "App Runner"),
    ("aws_instance", "container", "service", "Amazon EC2"),
    ("aws_lambda_function", "container", "function", "AWS Lambda"),
    ("aws_db_instance", "container", "database", "Amazon RDS"),
    ("aws_rds_cluster", "container", "database", "Amazon Aurora"),
    ("aws_dynamodb_table", "container", "database", "DynamoDB"),
    ("aws_elasticache", "container", "cache", "ElastiCache"),
    ("aws_sqs_queue", "container", "queue", "Amazon SQS"),
    ("aws_sns_topic", "container", "queue", "Amazon SNS"),
    ("aws_msk_cluster", "container", "queue", "Amazon MSK"),
    ("aws_s3_bucket", "container", "storage", "Amazon S3"),
    ("aws_opensearch_domain", "container", "search", "OpenSearch"),
    ("aws_lb", "container", "gateway", "Elastic Load Balancing"),
    ("aws_apigatewayv2_api", "container", "gateway", "API Gateway"),
    ("aws_cloudfront_distribution", "container", "gateway", "CloudFront"),
    ("google_cloud_run", "container", "service", "Cloud Run"),
    ("google_cloudfunctions", "container", "function", "Cloud Functions"),
    ("google_compute_instance", "container", "service", "Compute Engine"),
    ("google_sql_database_instance", "container", "database", "Cloud SQL"),
    ("google_firestore_database", "container", "database", "Firestore"),
    ("google_redis_instance", "container", "cache", "Memorystore"),
    ("google_pubsub_topic", "container", "queue", "Pub/Sub"),
    ("google_storage_bucket", "container", "storage", "Cloud Storage"),
    ("azurerm_container_app", "container", "service", "Container Apps"),
    ("azurerm_linux_web_app", "container", "service", "App Service"),
    ("azurerm_static_web_app", "container", "webapp", "Static Web Apps"),
    ("azurerm_linux_virtual_machine", "container", "service", "Azure VM"),
    ("azurerm_linux_function_app", "container", "function", "Azure Functions"),
    ("azurerm_postgresql_flexible_server", "container", "database", "Azure PostgreSQL"),
    ("azurerm_mssql_server", "container", "database", "Azure SQL"),
    ("azurerm_cosmosdb_account", "container", "database", "Cosmos DB"),
    ("azurerm_redis_cache", "container", "cache", "Azure Cache for Redis"),
    ("azurerm_servicebus_queue", "container", "queue", "Service Bus"),
    ("azurerm_storage_account", "container", "storage", "Azure Storage"),
)
# Pieces of a resource above, which would only add noise as boxes of their own.
PIECES = re.compile(
    r"^aws_(s3_bucket_|lb_|elasticache_(subnet|parameter)|sqs_queue_|sns_topic_|vpc_|lambda_(permission|layer))"
    r"|^google_(cloud_run_\w*iam|storage_bucket_|pubsub_topic_iam|compute_instance_(template|iam)|container_node)"
    r"|^azurerm_(postgresql_flexible_server_|container_app_environment_|virtual_network_|storage_account_)"
)


def terraform(b: Builder) -> None:
    options = hcl2.SerializationOptions(strip_string_quotes=True, explicit_blocks=False, with_comments=False)
    bodies: dict[str, tuple[str, str]] = {}
    ids: dict[str, str] = {}
    for path in b.sources("*.tf"):
        text = b.tree.read(path)
        if not text.strip():
            continue
        try:
            data = hcl2.loads(text, serialization_options=options)
        except Exception as e:  # the parser raises several unrelated types on bad input
            b.warn(f"{path}: not readable as HCL ({type(e).__name__})")
            continue
        with b.reading(path):
            for block in data.get("resource", []):
                for kind, named in block.items():
                    row = next((r for r in RESOURCES if kind.startswith(r[0])), None)
                    if row is None or PIECES.match(kind):
                        continue
                    for name, body in named.items():
                        label = name.replace("_", " ").replace("-", " ").strip().title()
                        key = name if name not in ids.values() and name not in ("this", "main", "default") else ""
                        ids[f"{kind}.{name}"] = b.element(
                            key or f"{kind.split('_', 1)[1]}-{name}",
                            kind=row[1],
                            type=row[2],
                            technology=row[3],
                            name=label if key else row[3],
                            source=path,
                        )
                        bodies[f"{kind}.{name}"] = (ids[f"{kind}.{name}"], json.dumps(body, default=str))
            for block in data.get("module", []):
                for name, body in block.items():
                    source = str(body.get("source", "")) if isinstance(body, dict) else ""
                    if source.startswith("."):
                        continue
                    id = b.element(f"module-{name}", kind="container", name=name, technology=source, source=path)
                    ids[f"module.{name}"] = id
                    bodies[f"module.{name}"] = (id, json.dumps(body, default=str))
    for address, (id, body) in bodies.items():
        for other, target in ids.items():
            if other == address or target == id or not re.search(rf"\b{re.escape(other)}\b", body):
                continue
            a, t = b.elements[id], b.elements[target]
            if t.kind == "node" and a.kind == "container":
                a.runs_on = [*a.runs_on, *([target] if target not in a.runs_on else [])]
            elif t.kind == "node" and a.kind == "node":
                a.parent = a.parent or target
            elif t.kind == "container" and a.kind == "container":
                b.relate(id, target, kind_of_use(t))


# --------------------------------------------------------------------------- GitHub Actions


def workflows(b: Builder) -> None:
    paths = b.tree.glob(".github/workflows/*.yml", ".github/workflows/*.yaml")
    if not paths:
        return
    ci = b.element("ci", kind="container", type="pipeline", name="CI", technology="GitHub Actions")
    for path in paths:
        for d in yaml_documents(b, path):
            stem = PurePosixPath(path).stem
            jobs = d.get("jobs") if isinstance(d.get("jobs"), dict) else {}
            triggers = d.get("on", d.get(True)) or []
            names = list(triggers) if isinstance(triggers, dict | list) else [triggers]
            id = b.element(
                f"wf-{stem}",
                kind="component",
                type="pipeline",
                name=str(d.get("name") or stem),
                description=f"Runs on {', '.join(map(str, names))}." if names else "",
                parent=ci,
                source=path,
            )
            for job in (jobs or {}).values():
                uses = str(job.get("uses", "")) if isinstance(job, dict) else ""
                if m := re.match(r"([\w.-]+/[\w.-]+)/\.github/workflows/([\w.-]+)", uses):
                    other = b.element(m[1], kind="system", type="system", name=m[1], external=True)
                    b.relate(id, other, "uses", label=m[2], source=path)
                elif uses.startswith("./"):
                    b.relate(id, f"wf-{PurePosixPath(uses).stem}", "calls", source=path)
