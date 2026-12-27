"""Infrastructure from the model: Compose, Kubernetes, and OpenTofu for three clouds.

Everything here follows the fleet's rules: ports on loopback, secrets by reference, four labels
on every cloud resource, and the same variables whichever cloud is chosen. Nothing is applied.
"""

from __future__ import annotations

import re
from io import StringIO
from typing import Any

from ruamel.yaml import YAML

from ..model import STORES, Element, Model, slug

IMAGES = {
    "postgres": ("postgres:18", 5432, "/var/lib/postgresql"),
    "mysql": ("mysql:9", 3306, "/var/lib/mysql"),
    "mongo": ("mongo:8", 27017, "/data/db"),
    "neo4j": ("neo4j:5", 7687, "/data"),
    "redis": ("redis:8", 6379, "/data"),
    "rabbitmq": ("rabbitmq:4", 5672, "/var/lib/rabbitmq"),
    "nats": ("nats:2", 4222, ""),
    "kafka": ("apache/kafka:4.1.0", 9092, "/var/lib/kafka/data"),
    "elastic": ("elasticsearch:9.2.0", 9200, "/usr/share/elasticsearch/data"),
    "vector": ("qdrant/qdrant:v1.16.0", 6333, "/qdrant/storage"),
    "qdrant": ("qdrant/qdrant:v1.16.0", 6333, "/qdrant/storage"),
    "s3": ("minio/minio:latest", 9000, "/data"),
}
FALLBACK = {"database": "postgres", "cache": "redis", "queue": "rabbitmq", "search": "elastic", "storage": "s3"}


def deployable(model: Model) -> list[Element]:
    skip = {"cli", "mobile", "desktop", "library", "pipeline", "module", "user", "system"}
    return [
        e
        for e in model.elements
        if e.kind == "container" and not e.external and e.type not in skip and e.status != "deprecated"
    ]


def stock(e: Element) -> tuple[str, int, str]:
    """The stock image, port and data folder of a store."""
    text = f"{e.technology} {e.image}".lower()
    key = next((k for k in IMAGES if k in text), FALLBACK.get(e.type, "postgres"))
    image, port, folder = IMAGES[key]
    return e.image or image, e.port or port, folder


def _dump(*documents: Any) -> str:
    y = YAML()
    y.width = 4096
    y.indent(mapping=2, sequence=4, offset=2)
    out = StringIO()
    if len(documents) == 1:
        y.dump(documents[0], out)
    else:
        y.explicit_start = True
        y.dump_all(documents, out)
    return out.getvalue()


def _needs(model: Model, e: Element, among: set[str]) -> list[str]:
    return sorted({r.to for r in model.relations if r.from_ == e.id and r.to in among and r.kind != "subscribes"})


# --------------------------------------------------------------------------- Compose


def compose(model: Model) -> dict[str, str]:
    parts = deployable(model)
    ids = {e.id for e in parts}
    services: dict[str, Any] = {}
    volumes: dict[str, Any] = {}
    secrets: list[str] = []
    settings: list[str] = []
    taken: set[int] = set()
    cyclic = _cycle_edges(model, ids)
    for e in parts:
        s: dict[str, Any] = {}
        env = {k: _reference(k, v, secrets) for k, v in e.env.items()}
        port, folder = e.port, ""
        if e.type in STORES:
            s["image"], port, folder = stock(e)
            if s["image"].startswith("postgres") and not {"POSTGRES_PASSWORD", "POSTGRES_HOST_AUTH_METHOD"} & set(env):
                name = f"{_env(e.id)}_PASSWORD"
                env["POSTGRES_PASSWORD"] = _reference(name, f"${{{name}}}", secrets)
        elif e.image:
            s["image"] = e.image
        else:
            s["build"] = f"./{e.id}"
            port = port or 8000
        if env:
            s["environment"] = env
        # A store is reached by name from the other services, so it needs no port on the host.
        if port and e.type not in STORES and e.type not in ("worker", "job"):
            host = port
            while host in taken:
                host += 1
            taken.add(host)
            name = f"{_env(e.id)}_PORT"
            settings.append(f"{name}={host}")
            s["ports"] = [f"127.0.0.1:${{{name}:-{host}}}:{port}"]
        if folder:
            s["volumes"] = [f"{e.id}-data:{folder}"]
            volumes[f"{e.id}-data"] = None
        if needs := [n for n in _needs(model, e, ids) if (e.id, n) not in cyclic]:
            s["depends_on"] = needs
        if e.type != "job":
            s["restart"] = "unless-stopped"
        if e.replicas and e.replicas > 1 and "ports" not in s:
            s["deploy"] = {"replicas": e.replicas}
        services[e.id] = s
    out = {"services": services, **({"volumes": volumes} if volumes else {})}
    head = "# Generated from the architecture model. Change the model, not this file.\n"
    example = ["# Copy to .env and fill in. Never commit .env.", *(f"{n}=" for n in dict.fromkeys(secrets)), *settings]
    return {"docker-compose.yml": head + _dump(out), ".env.example": "\n".join(example) + "\n"}


def _reference(name: str, value: str, secrets: list[str]) -> str:
    """A `${NAME}` value has to come from the environment, and Compose should say so when it does not."""
    if m := re.fullmatch(r"\$\{(\w+)\}", value):
        secrets.append(m[1])
        return f"${{{m[1]}:?set {m[1]} in .env}}"
    return value.replace("$", "$$")


def _env(id: str) -> str:
    return re.sub(r"\W", "_", id).upper()


def _cycle_edges(model: Model, ids: set[str]) -> set[tuple[str, str]]:
    """Compose refuses a depends_on cycle, so the edge that closes one is left out."""
    after = {i: sorted({r.to for r in model.relations if r.from_ == i and r.to in ids}) for i in ids}
    back: set[tuple[str, str]] = set()
    state: dict[str, int] = {}

    def visit(node: str) -> None:
        state[node] = 1
        for n in after[node]:
            if state.get(n) == 1:
                back.add((node, n))
            elif n not in state:
                visit(n)
        state[node] = 2

    for i in sorted(ids):
        if i not in state:
            visit(i)
    return back


# --------------------------------------------------------------------------- Kubernetes


def kubernetes(model: Model) -> dict[str, str]:
    name = slug(model.name, "app").replace("_", "-")[:50].strip("-")
    out = {"namespace.yaml": _dump({"apiVersion": "v1", "kind": "Namespace", "metadata": {"name": name}})}
    parts = deployable(model)
    ids = {e.id for e in parts}
    secrets: dict[str, list[str]] = {}
    for e in parts:
        if e.type == "gateway":
            continue
        documents = _workload(e, name, secrets)
        out[f"{_dns(e.id)}.yaml"] = _dump(*documents) if len(documents) > 1 else _dump(documents[0])
    ports = {e.id: (stock(e)[1] if e.type in STORES else e.port or 8000) for e in parts}
    for e in parts:
        if e.type == "gateway":
            routes = [t for t in _needs(model, e, ids) if t != e.id]
            out[f"{_dns(e.id)}.yaml"] = _dump(_ingress(e, name, routes, ports))
    if secrets:
        lines = ["# The secrets the workloads expect. Create them from your secret manager; never commit values.", ""]
        for key, names in secrets.items():
            args = " ".join(f"--from-literal={n}=..." for n in names)
            lines.append(f"kubectl -n {name} create secret generic {key} {args}")
        out["SECRETS.md"] = "\n".join(["# Secrets", "", *("```bash", *lines, "```")]) + "\n"
    return out


def _dns(id: str) -> str:
    return id.replace("_", "-")[:63].strip("-")


def _workload(e: Element, namespace: str, secrets: dict[str, list[str]]) -> list[dict[str, Any]]:
    id, store = _dns(e.id), e.type in STORES
    image, port, folder = stock(e) if store else (e.image or f"{id}:latest", e.port or 8000, "")
    labels = {"app.kubernetes.io/name": id, "app.kubernetes.io/part-of": namespace}
    env = []
    for k, v in e.env.items():
        if m := re.fullmatch(r"\$\{(\w+)\}", v):
            secrets.setdefault(f"{id}-secrets", []).append(m[1])
            env.append({"name": k, "valueFrom": {"secretKeyRef": {"name": f"{id}-secrets", "key": m[1]}}})
        else:
            env.append({"name": k, "value": v})
    container: dict[str, Any] = {"name": id, "image": image}
    serves = e.type not in ("worker", "job")
    if serves:
        container["ports"] = [{"containerPort": port}]
        probe = {"tcpSocket": {"port": port}, "periodSeconds": 10}
        container["readinessProbe"] = probe
        container["livenessProbe"] = {**probe, "initialDelaySeconds": 20}
    if env:
        container["env"] = env
    container["resources"] = {"requests": {"cpu": "100m", "memory": "128Mi"}, "limits": {"memory": "512Mi"}}
    container["securityContext"] = {"allowPrivilegeEscalation": False, "capabilities": {"drop": ["ALL"]}}
    if folder:
        container["volumeMounts"] = [{"name": "data", "mountPath": folder}]
    pod: dict[str, Any] = {"containers": [container]}
    meta = {"name": id, "namespace": namespace, "labels": labels}
    template = {"metadata": {"labels": labels}, "spec": pod}
    selector = {"matchLabels": {"app.kubernetes.io/name": id}}
    if e.type == "job":
        pod["restartPolicy"] = "Never"
        return [
            {
                "apiVersion": "batch/v1",
                "kind": "Job",
                "metadata": meta,
                "spec": {"backoffLimit": 2, "template": template},
            }
        ]
    documents: list[dict[str, Any]] = []
    if store:
        claim = {
            "metadata": {"name": "data"},
            "spec": {"accessModes": ["ReadWriteOnce"], "resources": {"requests": {"storage": "10Gi"}}},
        }
        spec = {"serviceName": id, "replicas": e.replicas or 1, "selector": selector, "template": template}
        if folder:
            spec["volumeClaimTemplates"] = [claim]
        documents.append({"apiVersion": "apps/v1", "kind": "StatefulSet", "metadata": meta, "spec": spec})
    else:
        spec = {"replicas": e.replicas if e.replicas is not None else 2, "selector": selector, "template": template}
        documents.append({"apiVersion": "apps/v1", "kind": "Deployment", "metadata": meta, "spec": spec})
    if serves:
        service = {"selector": {"app.kubernetes.io/name": id}, "ports": [{"port": port, "targetPort": port}]}
        documents.append({"apiVersion": "v1", "kind": "Service", "metadata": meta, "spec": service})
    return documents


def _ingress(e: Element, namespace: str, routes: list[str], ports: dict[str, int]) -> dict[str, Any]:
    paths = [
        {
            "path": "/" if i == 0 else f"/{_dns(r)}",
            "pathType": "Prefix",
            "backend": {"service": {"name": _dns(r), "port": {"number": ports[r]}}},
        }
        for i, r in enumerate(routes)
    ]
    spec: dict[str, Any] = {"rules": [{"http": {"paths": paths}}]} if paths else {}
    return {
        "apiVersion": "networking.k8s.io/v1",
        "kind": "Ingress",
        "metadata": {"name": _dns(e.id), "namespace": namespace},
        "spec": spec,
    }


# --------------------------------------------------------------------------- OpenTofu

VARIABLES = """variable "project" {
  description = "Name used for every resource and in the labels."
  type        = string
  default     = "%(project)s"
}

variable "env" {
  description = "Environment: dev or prod."
  type        = string
  default     = "dev"
  validation {
    condition     = contains(["dev", "prod"], var.env)
    error_message = "env is dev or prod."
  }
}

variable "source_repo" {
  description = "Repository this infrastructure is declared in."
  type        = string
  default     = "%(project)s"
}

variable "region" {
  description = "Region to deploy to."
  type        = string
  default     = "%(region)s"
}

variable "images" {
  description = "Container image per service, by digest in production."
  type        = map(string)
  default%(gap)s = {%(images)s}
}
"""
REGION = {"aws": "eu-central-1", "gcp": "europe-west1", "azure": "westeurope"}


def tofu(model: Model, cloud: str) -> dict[str, str]:
    """One root per cloud with the same variables, so the provider is a choice and not a rewrite."""
    out: dict[str, str] = {}
    for name in ("aws", "gcp", "azure") if cloud == "all" else (cloud,):
        out |= _cloud(model, name)
    return out


def _cloud(model: Model, cloud: str) -> dict[str, str]:
    parts = [e for e in deployable(model)]
    project = slug(model.name, "app").replace("_", "-")[:20].strip("-")
    apps = [e for e in parts if e.type not in STORES and e.type != "gateway"]
    build = {"aws": _aws, "gcp": _gcp, "azure": _azure}[cloud]
    blocks: list[str] = []
    left_out: list[str] = []
    for e in parts:
        block = build(e)
        if block:
            blocks.append(block.strip("\n"))
        else:
            left_out.append(
                f"- **{e.name}** ({e.technology or e.type}): no managed service is mapped for it on this cloud."
            )
    width = max((len(_tf(e.id)) for e in apps), default=0)
    images = "".join(f'\n    {_tf(e.id):<{width}} = "{e.image or f"example.invalid/{_dns(e.id)}:dev"}"' for e in apps)
    root = f"infra/{cloud}"
    readme = [
        f"# {model.name} on {cloud.upper() if cloud != 'azure' else 'Azure'}",
        "",
        "Generated from the architecture model. Nothing here has been applied, and applying it costs money.",
        "",
        "```bash",
        "tofu init",
        "tofu plan -var env=dev",
        "```",
        "",
        "Set `images` to your own images before the first plan that you mean to apply. Add a remote state backend with locking.",
    ]
    if left_out:
        readme += ["", "## Not covered", "", *left_out]
    return {
        f"{root}/versions.tf": PROVIDERS[cloud],
        f"{root}/variables.tf": VARIABLES
        % {
            "project": project,
            "region": REGION[cloud],
            "images": f"{images}\n  " if images else "",
            "gap": "" if images else "    ",
        },
        f"{root}/main.tf": "\n\n".join([BASE[cloud](bool(apps)).strip("\n"), *blocks]) + "\n",
        f"{root}/README.md": "\n".join(readme) + "\n",
    }


def _tf(id: str) -> str:
    out = re.sub(r"\W", "_", id)
    return f"_{out}" if out[0].isdigit() else out


def _short(id: str, n: int) -> str:
    return _dns(id)[:n].strip("-")


def _env_blocks(e: Element, shape: str) -> str:
    """Plain settings only. A `${NAME}` is a secret, so it is listed for the secret manager instead."""
    return "".join(
        shape % (k, v.replace("\\", "\\\\").replace('"', '\\"').replace("${", "$${"))
        for k, v in e.env.items()
        if not v.startswith("${")
    )


def _secret_note(e: Element) -> str:
    names = [k for k, v in e.env.items() if v.startswith("${")]
    return f"# Secrets to wire from the secret manager: {', '.join(names)}\n" if names else ""


PROVIDERS = {
    "aws": """terraform {
  required_version = ">= 1.8"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region = var.region
  default_tags {
    tags = local.labels
  }
}
""",
    "gcp": """terraform {
  required_version = ">= 1.8"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 7.0"
    }
  }
}

# The project id comes from GOOGLE_PROJECT, so no account identifier is written here.
provider "google" {
  region         = var.region
  default_labels = local.labels
}
""",
    "azure": """terraform {
  required_version = ">= 1.8"
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
  }
}

# The subscription comes from ARM_SUBSCRIPTION_ID, so no account identifier is written here.
provider "azurerm" {
  features {}
}
""",
}
LABELS = """locals {
  name = "${var.project}-${var.env}"
  labels = {
    project    = var.project
    env        = var.env
    managed-by = "opentofu"
    source     = var.source_repo
  }
}
"""


def _aws_base(apps: bool) -> str:
    network = """
data "aws_availability_zones" "here" {
  state = "available"
}

resource "aws_vpc" "main" {
  cidr_block           = "10.0.0.0/16"
  enable_dns_hostnames = true
}

resource "aws_subnet" "private" {
  count             = 2
  vpc_id            = aws_vpc.main.id
  cidr_block        = cidrsubnet(aws_vpc.main.cidr_block, 8, count.index)
  availability_zone = data.aws_availability_zones.here.names[count.index]
}

resource "aws_security_group" "inside" {
  name_prefix = "${local.name}-inside-"
  description = "Traffic between the parts of this system."
  vpc_id      = aws_vpc.main.id

  ingress {
    description = "From each other"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    self        = true
  }
  egress {
    description = "Out"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}
"""
    cluster = """
resource "aws_ecs_cluster" "main" {
  name = local.name
}

resource "aws_cloudwatch_log_group" "main" {
  name              = "/ecs/${local.name}"
  retention_in_days = 30
}

data "aws_iam_policy_document" "tasks" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "execution" {
  name_prefix        = "${local.name}-"
  assume_role_policy = data.aws_iam_policy_document.tasks.json
}

resource "aws_iam_role_policy_attachment" "execution" {
  role       = aws_iam_role.execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}
"""
    return LABELS + network + (cluster if apps else "")


def _aws(e: Element) -> str:
    id = _tf(e.id)
    if e.type == "database":
        engine = "mysql" if "mysql" in e.technology.lower() else "postgres"
        if e.technology and not re.search("postgres|mysql|sql", e.technology, re.I):
            return ""
        return f"""
resource "aws_db_subnet_group" "{id}" {{
  name_prefix = "${{local.name}}-"
  subnet_ids  = aws_subnet.private[*].id
}}

# RDS creates the password and keeps it in Secrets Manager, so none is written here.
resource "aws_db_instance" "{id}" {{
  identifier_prefix           = "${{local.name}}-{_short(e.id, 20)}-"
  engine                      = "{engine}"
  instance_class              = "db.t4g.micro"
  allocated_storage           = 20
  storage_encrypted           = true
  username                    = "app"
  manage_master_user_password = true
  db_subnet_group_name        = aws_db_subnet_group.{id}.name
  vpc_security_group_ids      = [aws_security_group.inside.id]
  multi_az                    = var.env == "prod"
  backup_retention_period     = 7
  deletion_protection         = var.env == "prod"
  skip_final_snapshot         = var.env != "prod"
  final_snapshot_identifier   = "${{local.name}}-{_short(e.id, 20)}-final"
}}"""
    if e.type == "cache":
        return f"""
resource "aws_elasticache_subnet_group" "{id}" {{
  name       = "${{local.name}}-{_short(e.id, 20)}"
  subnet_ids = aws_subnet.private[*].id
}}

resource "aws_elasticache_replication_group" "{id}" {{
  replication_group_id       = "${{local.name}}-{_short(e.id, 14)}"
  description                = "{_text(e)}"
  engine                     = "valkey"
  node_type                  = "cache.t4g.micro"
  num_cache_clusters         = var.env == "prod" ? 2 : 1
  automatic_failover_enabled = var.env == "prod"
  at_rest_encryption_enabled = true
  transit_encryption_enabled = true
  subnet_group_name          = aws_elasticache_subnet_group.{id}.name
  security_group_ids         = [aws_security_group.inside.id]
}}"""
    if e.type == "queue":
        return f"""
resource "aws_sqs_queue" "{id}_failed" {{
  name                    = "${{local.name}}-{_short(e.id, 40)}-failed"
  sqs_managed_sse_enabled = true
}}

resource "aws_sqs_queue" "{id}" {{
  name                    = "${{local.name}}-{_short(e.id, 40)}"
  sqs_managed_sse_enabled = true
  redrive_policy = jsonencode({{
    deadLetterTargetArn = aws_sqs_queue.{id}_failed.arn
    maxReceiveCount     = 5
  }})
}}"""
    if e.type == "storage":
        return f"""
resource "aws_s3_bucket" "{id}" {{
  bucket_prefix = "${{local.name}}-{_short(e.id, 10)}-"
}}

resource "aws_s3_bucket_public_access_block" "{id}" {{
  bucket                  = aws_s3_bucket.{id}.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}}"""
    if e.type == "search":
        if "vector" in e.technology.lower():
            return ""
        return f"""
resource "aws_opensearch_domain" "{id}" {{
  domain_name = "${{local.name}}-{_short(e.id, 6)}"
  cluster_config {{
    instance_type = "t3.small.search"
  }}
  ebs_options {{
    ebs_enabled = true
    volume_size = 10
  }}
  encrypt_at_rest {{
    enabled = true
  }}
  node_to_node_encryption {{
    enabled = true
  }}
  vpc_options {{
    subnet_ids         = [aws_subnet.private[0].id]
    security_group_ids = [aws_security_group.inside.id]
  }}
}}"""
    if e.type == "gateway":
        return f"""
resource "aws_lb" "{id}" {{
  name               = "${{local.name}}-{_short(e.id, 8)}"
  internal           = true # make it public only with a listener that serves TLS
  load_balancer_type = "application"
  subnets            = aws_subnet.private[*].id
  security_groups    = [aws_security_group.inside.id]
}}"""
    env = _env_blocks(e, '\n      {{ name = "%s", value = "%s" }},'.replace("{{", "{").replace("}}", "}"))
    port = e.port or 8000
    ports = "" if e.type in ("worker", "job") else f"\n    portMappings = [{{ containerPort = {port} }}]"
    pad = " " * (len("portMappings") if ports else len("image"))
    task = f"""
{_secret_note(e)}resource "aws_ecs_task_definition" "{id}" {{
  family                   = "${{local.name}}-{_dns(e.id)}"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 256
  memory                   = 512
  execution_role_arn       = aws_iam_role.execution.arn
  container_definitions = jsonencode([{{
    {("name" + pad)[: len(pad)]} = "{_dns(e.id)}"
    {("image" + pad)[: len(pad)]} = var.images["{id}"]{ports}
    environment = [{env}
    ]
    logConfiguration = {{
      logDriver = "awslogs"
      options = {{
        awslogs-group         = aws_cloudwatch_log_group.main.name
        awslogs-region        = var.region
        awslogs-stream-prefix = "{_dns(e.id)}"
      }}
    }}
  }}])
}}"""
    if e.type in ("job", "function"):
        return task
    return f"""{task}

resource "aws_ecs_service" "{id}" {{
  name            = "{_dns(e.id)}"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.{id}.arn
  launch_type     = "FARGATE"
  desired_count   = {e.replicas if e.replicas is not None else 2}
  network_configuration {{
    subnets         = aws_subnet.private[*].id
    security_groups = [aws_security_group.inside.id]
  }}
}}"""


def _text(e: Element) -> str:
    return re.sub(r'["\\$]', "", e.description or e.name)[:200]


def _gcp_base(apps: bool) -> str:
    return (
        LABELS
        + """
resource "google_compute_network" "main" {
  name                    = local.name
  auto_create_subnetworks = false
}

resource "google_compute_subnetwork" "main" {
  name                     = local.name
  network                  = google_compute_network.main.id
  region                   = var.region
  ip_cidr_range            = "10.0.0.0/20"
  private_ip_google_access = true
}
"""
    )


def _gcp(e: Element) -> str:
    id, name = _tf(e.id), f"${{local.name}}-{_short(e.id, 30)}"
    if e.type == "database":
        if e.technology and not re.search("postgres|mysql|sql", e.technology, re.I):
            return ""
        version = "MYSQL_8_4" if "mysql" in e.technology.lower() else "POSTGRES_17"
        return f"""
resource "google_sql_database_instance" "{id}" {{
  name                = "{name}"
  database_version    = "{version}"
  region              = var.region
  deletion_protection = var.env == "prod"
  settings {{
    tier              = "db-f1-micro"
    edition           = "ENTERPRISE"
    availability_type = var.env == "prod" ? "REGIONAL" : "ZONAL"
    backup_configuration {{
      enabled = true
    }}
    ip_configuration {{
      ssl_mode = "ENCRYPTED_ONLY"
    }}
  }}
}}"""
    if e.type == "cache":
        return f"""
resource "google_redis_instance" "{id}" {{
  name                    = "{name}"
  region                  = var.region
  memory_size_gb          = 1
  tier                    = var.env == "prod" ? "STANDARD_HA" : "BASIC"
  authorized_network      = google_compute_network.main.id
  transit_encryption_mode = "SERVER_AUTHENTICATION"
}}"""
    if e.type == "queue":
        return f"""
resource "google_pubsub_topic" "{id}" {{
  name = "{name}"
}}

resource "google_pubsub_subscription" "{id}" {{
  name  = "{name}"
  topic = google_pubsub_topic.{id}.id
}}"""
    if e.type == "storage":
        return f"""
resource "google_storage_bucket" "{id}" {{
  name                        = "{name}"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
}}"""
    if e.type in ("search", "gateway"):
        return ""
    env = _env_blocks(e, '\n      env {\n        name  = "%s"\n        value = "%s"\n      }')
    vpc = """vpc_access {
      network_interfaces {
        network    = google_compute_network.main.id
        subnetwork = google_compute_subnetwork.main.id
      }
    }"""
    if e.type == "job":
        inner = env.replace("\n      ", "\n        ")
        return f"""
{_secret_note(e)}resource "google_cloud_run_v2_job" "{id}" {{
  name                = "{name}"
  location            = var.region
  deletion_protection = var.env == "prod"
  template {{
    template {{
      containers {{
        image = var.images["{id}"]{inner}
      }}
    }}
  }}
}}"""
    port = "" if e.type == "worker" else f"\n      ports {{\n        container_port = {e.port or 8000}\n      }}"
    low = 1 if e.type == "worker" else 0
    return f"""
{_secret_note(e)}resource "google_cloud_run_v2_service" "{id}" {{
  name                = "{name}"
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER"
  deletion_protection = var.env == "prod"
  template {{
    scaling {{
      min_instance_count = {low}
      max_instance_count = {max(e.replicas or 2, 1)}
    }}
    {vpc}
    containers {{
      image = var.images["{id}"]{port}{env}
    }}
  }}
}}"""


def _azure_base(apps: bool) -> str:
    cluster = """
resource "azurerm_log_analytics_workspace" "main" {
  name                = local.name
  resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location
  retention_in_days   = 30
  tags                = local.labels
}

resource "azurerm_container_app_environment" "main" {
  name                       = local.name
  resource_group_name        = azurerm_resource_group.main.name
  location                   = azurerm_resource_group.main.location
  log_analytics_workspace_id = azurerm_log_analytics_workspace.main.id
  tags                       = local.labels
}
"""
    return (
        LABELS
        + """
data "azurerm_client_config" "me" {}

resource "azurerm_resource_group" "main" {
  name     = local.name
  location = var.region
  tags     = local.labels
}
"""
        + (cluster if apps else "")
    )


def _azure(e: Element) -> str:
    id, name = _tf(e.id), f"${{local.name}}-{_short(e.id, 20)}"
    where = """resource_group_name = azurerm_resource_group.main.name
  location            = azurerm_resource_group.main.location"""
    if e.type == "database":
        if e.technology and "postgres" not in e.technology.lower():
            return ""
        return f"""
# Sign-in is by Microsoft Entra identity only, so there is no password to keep.
resource "azurerm_postgresql_flexible_server" "{id}" {{
  name                          = "{name}"
  {where.replace("location     ", "location               ").replace("group_name =", "group_name           =")}
  version                       = "17"
  sku_name                      = "B_Standard_B1ms"
  storage_mb                    = 32768
  public_network_access_enabled = false
  authentication {{
    active_directory_auth_enabled = true
    password_auth_enabled         = false
    tenant_id                     = data.azurerm_client_config.me.tenant_id
  }}
  tags = local.labels
  lifecycle {{
    ignore_changes = [zone]
  }}
}}"""
    if e.type == "cache":
        return f"""
resource "azurerm_managed_redis" "{id}" {{
  name                = "{name}"
  {where}
  sku_name            = "Balanced_B0"
  default_database {{}}
  tags = local.labels
}}"""
    if e.type == "queue":
        return f"""
resource "azurerm_servicebus_namespace" "{id}" {{
  name                = "{name}"
  {where}
  sku                 = "Standard"
  minimum_tls_version = "1.2"
  tags                = local.labels
}}

resource "azurerm_servicebus_queue" "{id}" {{
  name               = "{_short(e.id, 40)}"
  namespace_id       = azurerm_servicebus_namespace.{id}.id
  max_delivery_count = 5
}}"""
    if e.type == "storage":
        return f"""
resource "azurerm_storage_account" "{id}" {{
  name                            = substr(replace("{name}", "-", ""), 0, 24)
  resource_group_name             = azurerm_resource_group.main.name
  location                        = azurerm_resource_group.main.location
  account_tier                    = "Standard"
  account_replication_type        = "ZRS"
  min_tls_version                 = "TLS1_2"
  allow_nested_items_to_be_public = false
  tags                            = local.labels
}}"""
    if e.type in ("search", "gateway"):
        return ""
    env = _env_blocks(e, '\n      env {\n        name  = "%s"\n        value = "%s"\n      }')
    container = f"""container {{
      name   = "{_short(e.id, 32)}"
      image  = var.images["{id}"]
      cpu    = 0.25
      memory = "0.5Gi"{env}
    }}"""
    if e.type == "job":
        return f"""
{_secret_note(e)}resource "azurerm_container_app_job" "{id}" {{
  name                         = "{_short(e.id, 32)}"
  resource_group_name          = azurerm_resource_group.main.name
  location                     = azurerm_resource_group.main.location
  container_app_environment_id = azurerm_container_app_environment.main.id
  replica_timeout_in_seconds   = 1800
  manual_trigger_config {{}}
  template {{
    {container}
  }}
  tags = local.labels
}}"""
    ingress = (
        ""
        if e.type == "worker"
        else f"""
  ingress {{
    target_port      = {e.port or 8000}
    external_enabled = false
    traffic_weight {{
      latest_revision = true
      percentage      = 100
    }}
  }}"""
    )
    return f"""
{_secret_note(e)}resource "azurerm_container_app" "{id}" {{
  name                         = "{_short(e.id, 32)}"
  resource_group_name          = azurerm_resource_group.main.name
  container_app_environment_id = azurerm_container_app_environment.main.id
  revision_mode                = "Single"
  template {{
    min_replicas = 1
    max_replicas = {max(e.replicas or 2, 1)}
    {container}
  }}{ingress}
  tags = local.labels
}}"""


BASE = {"aws": _aws_base, "gcp": _gcp_base, "azure": _azure_base}
