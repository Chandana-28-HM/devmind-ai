import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.ai.brain import brain
from app.ai.providers import LLMMessage


@dataclass
class ProjectAnalysis:
    project_type: str  # python, nodejs, go, java, rust, etc.
    framework: str | None
    has_dockerfile: bool
    has_docker_compose: bool
    has_ci_cd: bool
    build_tool: str | None
    test_command: str | None
    start_command: str | None
    port: int | None
    env_vars: list[str]
    dependencies: dict[str, str]
    database: str | None
    services: list[str]


@dataclass
class DevOpsOutput:
    dockerfile: str
    docker_compose: str
    github_actions: str
    gitlab_ci: str
    env_template: str
    kubernetes: dict[str, str]
    readme: str


class DevOpsAgent:
    def __init__(self, project_path: str | None = None):
        self.project_path = Path(project_path).resolve() if project_path else None
        self.analysis: ProjectAnalysis | None = None

    def set_project(self, project_path: str):
        self.project_path = Path(project_path).resolve()
        self.analysis = None

    def analyze_project(self) -> ProjectAnalysis:
        if self.analysis:
            return self.analysis

        if not self.project_path:
            return ProjectAnalysis(
                project_type="unknown",
                framework=None,
                has_dockerfile=False,
                has_docker_compose=False,
                has_ci_cd=False,
                build_tool=None,
                test_command=None,
                start_command=None,
                port=None,
                env_vars=[],
                dependencies={},
                database=None,
                services=[],
            )

        analysis = ProjectAnalysis(
            project_type="unknown",
            framework=None,
            has_dockerfile=False,
            has_docker_compose=False,
            has_ci_cd=False,
            build_tool=None,
            test_command=None,
            start_command=None,
            port=None,
            env_vars=[],
            dependencies={},
            database=None,
            services=[],
        )

        files = list(self.project_path.rglob("*"))
        file_names = [f.name for f in files if f.is_file()]

        # Detect project type
        if any(f in file_names for f in ["package.json", "pnpm-lock.yaml", "yarn.lock", "package-lock.json"]):
            analysis.project_type = "nodejs"
            analysis.build_tool = "npm"
            if "package.json" in file_names:
                pkg = json.loads((self.project_path / "package.json").read_text())
                analysis.dependencies = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
                scripts = pkg.get("scripts", {})
                analysis.test_command = scripts.get("test")
                analysis.start_command = scripts.get("start") or scripts.get("dev")
                
                deps = analysis.dependencies
                if "next" in deps:
                    analysis.framework = "nextjs"
                    analysis.port = 3000
                elif "react" in deps and "vite" in deps:
                    analysis.framework = "vite-react"
                    analysis.port = 5173
                elif "nuxt" in deps:
                    analysis.framework = "nuxt"
                    analysis.port = 3000
                elif "express" in deps:
                    analysis.framework = "express"
                    analysis.port = 3000
                elif "fastify" in deps:
                    analysis.framework = "fastify"
                    analysis.port = 3000
                elif "nestjs" in deps or "@nestjs/core" in deps:
                    analysis.framework = "nestjs"
                    analysis.port = 3000
                elif "svelte" in deps:
                    analysis.framework = "svelte"
                    analysis.port = 5173

        elif any(f in file_names for f in ["requirements.txt", "pyproject.toml", "setup.py", "Pipfile", "poetry.lock"]):
            analysis.project_type = "python"
            if "requirements.txt" in file_names:
                reqs = (self.project_path / "requirements.txt").read_text()
                for line in reqs.splitlines():
                    line = line.strip()
                    if line and not line.startswith("#"):
                        parts = re.split(r"[=<>!]", line)[0]
                        analysis.dependencies[parts.strip()] = ""
            elif "pyproject.toml" in file_names:
                analysis.build_tool = "poetry"
            elif "Pipfile" in file_names:
                analysis.build_tool = "pipenv"
            
            # Check for frameworks
            deps = {k.lower() for k in analysis.dependencies}
            if "fastapi" in deps:
                analysis.framework = "fastapi"
                analysis.port = 8000
            elif "django" in deps:
                analysis.framework = "django"
                analysis.port = 8000
            elif "flask" in deps:
                analysis.framework = "flask"
                analysis.port = 5000
            elif "starlette" in deps:
                analysis.framework = "starlette"
                analysis.port = 8000

        elif "go.mod" in file_names:
            analysis.project_type = "go"
            analysis.build_tool = "go mod"
            go_mod = (self.project_path / "go.mod").read_text()
            for line in go_mod.splitlines():
                if line.strip().startswith("require"):
                    break
            if "gin" in go_mod:
                analysis.framework = "gin"
                analysis.port = 8080
            elif "echo" in go_mod:
                analysis.framework = "echo"
                analysis.port = 8080
            elif "fiber" in go_mod:
                analysis.framework = "fiber"
                analysis.port = 8080

        elif "pom.xml" in file_names or "build.gradle" in file_names or "build.gradle.kts" in file_names:
            analysis.project_type = "java"
            if "pom.xml" in file_names:
                analysis.build_tool = "maven"
            else:
                analysis.build_tool = "gradle"
            if "spring-boot" in " ".join(file_names):
                analysis.framework = "spring-boot"
                analysis.port = 8080

        elif "Cargo.toml" in file_names:
            analysis.project_type = "rust"
            analysis.build_tool = "cargo"
            cargo = (self.project_path / "Cargo.toml").read_text()
            if "actix-web" in cargo:
                analysis.framework = "actix-web"
                analysis.port = 8080
            elif "axum" in cargo:
                analysis.framework = "axum"
                analysis.port = 8080
            elif "rocket" in cargo:
                analysis.framework = "rocket"
                analysis.port = 8000

        # Check for Docker files
        analysis.has_dockerfile = "Dockerfile" in file_names
        analysis.has_docker_compose = any(f in file_names for f in ["docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"])

        # Check for CI/CD
        analysis.has_ci_cd = any(
            (self.project_path / ".github" / "workflows").exists(),
            (self.project_path / ".gitlab-ci.yml").exists(),
            (self.project_path / ".circleci").exists(),
            (self.project_path / "Jenkinsfile").exists(),
        )

        # Check for database
        db_indicators = {
            "postgresql": ["psycopg", "pg8000", "asyncpg", "postgresql"],
            "mysql": ["pymysql", "mysqlclient", "mysql-connector"],
            "mongodb": ["pymongo", "motor", "mongoengine"],
            "redis": ["redis", "aioredis"],
            "sqlite": ["sqlite3", "aiosqlite"],
        }
        for db, indicators in db_indicators.items():
            if any(ind in " ".join(file_names).lower() or any(ind in dep.lower() for dep in analysis.dependencies) for ind in indicators):
                analysis.database = db
                break

        # Check for env vars
        if ".env.example" in file_names:
            env_content = (self.project_path / ".env.example").read_text()
            analysis.env_vars = [line.split("=")[0] for line in env_content.splitlines() if "=" in line and not line.startswith("#")]

        # Detect services from docker-compose or common patterns
        if analysis.has_docker_compose:
            for f in file_names:
                if "compose" in f and f.endswith((".yml", ".yaml")):
                    content = (self.project_path / f).read_text().lower()
                    if "postgres" in content: analysis.services.append("postgres")
                    if "mysql" in content: analysis.services.append("mysql")
                    if "redis" in content: analysis.services.append("redis")
                    if "mongodb" in content: analysis.services.append("mongodb")
                    if "rabbitmq" in content: analysis.services.append("rabbitmq")
                    if "kafka" in content: analysis.services.append("kafka")
                    if "nginx" in content: analysis.services.append("nginx")

        self.analysis = analysis
        return analysis

    async def generate_devops(self, use_ai: bool = True) -> DevOpsOutput:
        if not self.project_path:
            raise ValueError("No project path set")

        self.analyze_project()

        if use_ai:
            return await self._generate_with_ai()
        else:
            return self._generate_templates()

    def _generate_templates(self) -> DevOpsOutput:
        a = self.analysis

        # Dockerfile
        dockerfile = self._generate_dockerfile()

        # Docker Compose
        docker_compose = self._generate_docker_compose()

        # GitHub Actions
        github_actions = self._generate_github_actions()

        # GitLab CI
        gitlab_ci = self._generate_gitlab_ci()

        # Env template
        env_template = self._generate_env_template()

        # Kubernetes (basic)
        kubernetes = self._generate_kubernetes()

        # README
        readme = self._generate_readme()

        return DevOpsOutput(
            dockerfile=dockerfile,
            docker_compose=docker_compose,
            github_actions=github_actions,
            gitlab_ci=gitlab_ci,
            env_template=env_template,
            kubernetes=kubernetes,
            readme=readme,
        )

    def _generate_dockerfile(self) -> str:
        a = self.analysis

        if a.project_type == "nodejs":
            return self._dockerfile_nodejs()
        elif a.project_type == "python":
            return self._dockerfile_python()
        elif a.project_type == "go":
            return self._dockerfile_go()
        elif a.project_type == "java":
            return self._dockerfile_java()
        elif a.project_type == "rust":
            return self._dockerfile_rust()
        else:
            return "# Dockerfile - Project type not detected\n# Please customize for your project"

    def _dockerfile_nodejs(self) -> str:
        a = self.analysis
        port = a.port or 3000
        
        if a.framework == "nextjs":
            return f"""# Build stage
FROM node:20-alpine AS builder
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

# Production stage
FROM node:20-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production

COPY --from=builder /app/public ./public
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static

EXPOSE {port}
CMD ["node", "server.js"]
"""
        else:
            return f"""# Build stage
FROM node:20-alpine AS builder
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

# Production stage
FROM node:20-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production
COPY --from=builder /app/node_modules ./node_modules
COPY --from=builder /app/dist ./dist
COPY --from=builder /app/package*.json ./

EXPOSE {port}
CMD ["npm", "start"]
"""

    def _dockerfile_python(self) -> str:
        a = self.analysis
        port = a.port or 8000
        
        if a.framework == "fastapi":
            return f"""FROM python:3.11-slim
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \\
    gcc \\
    libpq-dev \\
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application
COPY . .

# Create non-root user
RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE {port}
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "{port}"]
"""
        elif a.framework == "django":
            return f"""FROM python:3.11-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \\
    gcc \\
    libpq-dev \\
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN python manage.py collectstatic --noinput
EXPOSE {port}
CMD ["gunicorn", "--bind", "0.0.0.0:{port}", "project.wsgi:application"]
"""
        else:
            return f"""FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE {port}
CMD ["python", "main.py"]
"""

    def _dockerfile_go(self) -> str:
        a = self.analysis
        port = a.port or 8080
        return f"""FROM golang:1.21-alpine AS builder
WORKDIR /app
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 GOOS=linux go build -o /app/bin

FROM alpine:3.18
WORKDIR /app
COPY --from=builder /app/bin .
EXPOSE {port}
CMD ["./bin"]
"""

    def _dockerfile_java(self) -> str:
        a = self.analysis
        port = a.port or 8080
        if a.build_tool == "maven":
            return f"""FROM maven:3.9-eclipse-temurin-21 AS builder
WORKDIR /app
COPY pom.xml .
COPY src ./src
RUN mvn clean package -DskipTests

FROM eclipse-temurin:21-jre
WORKDIR /app
COPY --from=builder /app/target/*.jar app.jar
EXPOSE {port}
CMD ["java", "-jar", "app.jar"]
"""
        else:
            return f"""FROM gradle:8-jdk21 AS builder
WORKDIR /app
COPY build.gradle* settings.gradle* ./
COPY src ./src
RUN gradle build -x test

FROM eclipse-temurin:21-jre
WORKDIR /app
COPY --from=builder /app/build/libs/*.jar app.jar
EXPOSE {port}
CMD ["java", "-jar", "app.jar"]
"""

    def _dockerfile_rust(self) -> str:
        a = self.analysis
        port = a.port or 8080
        return f"""FROM rust:1.74 AS builder
WORKDIR /app
COPY Cargo.toml Cargo.lock ./
RUN mkdir src && echo "fn main() {{}}" > src/main.rs
RUN cargo build --release
COPY src ./src
RUN cargo build --release

FROM debian:bookworm-slim
WORKDIR /app
COPY --from=builder /app/target/release/app .
EXPOSE {port}
CMD ["./app"]
"""

    def _generate_docker_compose(self) -> str:
        a = self.analysis
        services = {}
        
        # App service
        services["app"] = {
            "build": ".",
            "ports": [f"{a.port or 3000}:{a.port or 3000}"],
            "environment": ["ENV=production"],
            "env_file": [".env"],
            "depends_on": [],
            "restart": "unless-stopped",
        }

        # Database
        if a.database == "postgresql":
            services["postgres"] = {
                "image": "postgres:16-alpine",
                "environment": [
                    "POSTGRES_USER=${DB_USER}",
                    "POSTGRES_PASSWORD=${DB_PASSWORD}",
                    "POSTGRES_DB=${DB_NAME}",
                ],
                "volumes": ["postgres_data:/var/lib/postgresql/data"],
                "ports": ["5432:5432"],
                "healthcheck": {
                    "test": ["CMD-SHELL", "pg_isready -U ${DB_USER} -d ${DB_NAME}"],
                    "interval": "10s",
                    "timeout": "5s",
                    "retries": 5,
                },
            }
            services["app"]["depends_on"].append("postgres")

        elif a.database == "mysql":
            services["mysql"] = {
                "image": "mysql:8",
                "environment": [
                    "MYSQL_ROOT_PASSWORD=${DB_ROOT_PASSWORD}",
                    "MYSQL_DATABASE=${DB_NAME}",
                    "MYSQL_USER=${DB_USER}",
                    "MYSQL_PASSWORD=${DB_PASSWORD}",
                ],
                "volumes": ["mysql_data:/var/lib/mysql"],
                "ports": ["3306:3306"],
            }
            services["app"]["depends_on"].append("mysql")

        # Redis
        if "redis" in a.services or a.dependencies.get("redis") or a.dependencies.get("aioredis"):
            services["redis"] = {
                "image": "redis:7-alpine",
                "ports": ["6379:6379"],
                "volumes": ["redis_data:/data"],
                "healthcheck": {
                    "test": ["CMD", "redis-cli", "ping"],
                    "interval": "10s",
                    "timeout": "5s",
                    "retries": 5,
                },
            }
            services["app"]["depends_on"].append("redis")

        # Nginx
        if "nginx" in a.services:
            services["nginx"] = {
                "image": "nginx:alpine",
                "ports": ["80:80", "443:443"],
                "volumes": ["./nginx.conf:/etc/nginx/nginx.conf:ro"],
                "depends_on": ["app"],
            }

        # Build compose
        compose = {
            "version": "3.8",
            "services": services,
            "volumes": {},
        }

        if a.database == "postgresql":
            compose["volumes"]["postgres_data"] = {}
        elif a.database == "mysql":
            compose["volumes"]["mysql_data"] = {}
        
        if "redis" in services:
            compose["volumes"]["redis_data"] = {}

        import yaml
        return yaml.dump(compose, sort_keys=False, default_flow_style=False)

    def _generate_github_actions(self) -> str:
        a = self.analysis
        
        if a.project_type == "nodejs":
            return f"""name: CI/CD

on:
  push:
    branches: [main, develop]
  pull_request:
    branches: [main]

env:
  REGISTRY: ghcr.io
  IMAGE_NAME: ${{{{ github.repository }}}}

jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: '20'
          cache: 'npm'
      - run: npm ci
      - run: npm run lint

  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: '20'
          cache: 'npm'
      - run: npm ci
      - run: npm test

  build:
    needs: [lint, test]
    runs-on: ubuntu-latest
    if: github.event_name == 'push'
    steps:
      - uses: actions/checkout@v4
      - name: Set up Docker Buildx
        uses: docker/setup-buildx-action@v3
      - name: Log in to Container Registry
        uses: docker/login-action@v3
        with:
          registry: ${{{{ env.REGISTRY }}}}
          username: ${{{{ github.actor }}}}
          password: ${{{{ secrets.GITHUB_TOKEN }}}}
      - name: Extract metadata
        id: meta
        uses: docker/metadata-action@v5
        with:
          images: ${{{{ env.REGISTRY }}}}/${{{{ env.IMAGE_NAME }}}}
          tags: |
            type=ref,event=branch
            type=sha
      - name: Build and push
        uses: docker/build-push-action@v5
        with:
          context: .
          push: true
          tags: ${{{{ steps.meta.outputs.tags }}}}
          labels: ${{{{ steps.meta.outputs.labels }}}}
          cache-from: type=gha
          cache-to: type=gha,mode=max

  deploy:
    needs: build
    runs-on: ubuntu-latest
    if: github.ref == 'refs/heads/main'
    steps:
      - name: Deploy to production
        run: |
          echo "Deploy to your platform (Vercel, AWS, GCP, etc.)"
          # Add your deployment commands here
"""
        elif a.project_type == "python":
            return f"""name: CI/CD

on:
  push:
    branches: [main, develop]
  pull_request:
    branches: [main]

env:
  REGISTRY: ghcr.io
  IMAGE_NAME: ${{{{ github.repository }}}}

jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'
      - name: Install dependencies
        run: |
          python -m pip install --upgrade pip
          pip install -r requirements.txt
      - name: Lint with ruff
        run: ruff check .

  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'
      - name: Install dependencies
        run: |
          python -m pip install --upgrade pip
          pip install -r requirements.txt
      - name: Run tests
        run: pytest

  build:
    needs: [lint, test]
    runs-on: ubuntu-latest
    if: github.event_name == 'push'
    steps:
      - uses: actions/checkout@v4
      - name: Set up Docker Buildx
        uses: docker/setup-buildx-action@v3
      - name: Log in to Container Registry
        uses: docker/login-action@v3
        with:
          registry: ${{{{ env.REGISTRY }}}}
          username: ${{{{ github.actor }}}}
          password: ${{{{ secrets.GITHUB_TOKEN }}}}
      - name: Extract metadata
        id: meta
        uses: docker/metadata-action@v5
        with:
          images: ${{{{ env.REGISTRY }}}}/${{{{ env.IMAGE_NAME }}}}
          tags: |
            type=ref,event=branch
            type=sha
      - name: Build and push
        uses: docker/build-push-action@v5
        with:
          context: .
          push: true
          tags: ${{{{ steps.meta.outputs.tags }}}}
          labels: ${{{{ steps.meta.outputs.labels }}}}
          cache-from: type=gha
          cache-to: type=gha,mode=max

  deploy:
    needs: build
    runs-on: ubuntu-latest
    if: github.ref == 'refs/heads/main'
    steps:
      - name: Deploy to production
        run: |
          echo "Deploy to your platform (Railway, Render, AWS, GCP, etc.)"
          # Add your deployment commands here
"""
        else:
            return """name: CI/CD

on:
  push:
    branches: [main, develop]
  pull_request:
    branches: [main]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Run tests
        run: echo "Add test commands for your project"

  build:
    needs: test
    runs-on: ubuntu-latest
    if: github.event_name == 'push'
    steps:
      - uses: actions/checkout@v4
      - name: Build
        run: echo "Add build commands for your project"

  deploy:
    needs: build
    runs-on: ubuntu-latest
    if: github.ref == 'refs/heads/main'
    steps:
      - name: Deploy
        run: echo "Add deployment commands"
"""

    def _generate_gitlab_ci(self) -> str:
        a = self.analysis
        
        if a.project_type == "python":
            return """stages:
  - lint
  - test
  - build
  - deploy

variables:
  DOCKER_DRIVER: overlay2
  DOCKER_TLS_CERTDIR: "/certs"

before_script:
  - python -m pip install --upgrade pip
  - pip install -r requirements.txt

lint:
  stage: lint
  script:
    - ruff check .
  only:
    - merge_requests
    - main
    - develop

test:
  stage: test
  script:
    - pytest --cov=app --cov-report=xml
  coverage: '/TOTAL.*\s+(\d+\.\d+%)/'
  artifacts:
    reports:
      coverage_report:
        coverage_format: cobertura
        path: coverage.xml
  only:
    - merge_requests
    - main
    - develop

build:
  stage: build
  image: docker:24
  services:
    - docker:24-dind
  script:
    - docker login -u "$CI_REGISTRY_USER" -p "$CI_REGISTRY_PASSWORD" $CI_REGISTRY
    - docker build -t $CI_REGISTRY_IMAGE:$CI_COMMIT_SHA .
    - docker push $CI_REGISTRY_IMAGE:$CI_COMMIT_SHA
  only:
    - main
    - develop

deploy:
  stage: deploy
  script:
    - echo "Deploy to production"
    # Add deployment commands
  only:
    - main
  when: manual
"""
        elif a.project_type == "nodejs":
            return """stages:
  - lint
  - test
  - build
  - deploy

variables:
  DOCKER_DRIVER: overlay2
  DOCKER_TLS_CERTDIR: "/certs"

cache:
  paths:
    - node_modules/

before_script:
  - npm ci

lint:
  stage: lint
  script:
    - npm run lint
  only:
    - merge_requests
    - main
    - develop

test:
  stage: test
  script:
    - npm test
  only:
    - merge_requests
    - main
    - develop

build:
  stage: build
  image: docker:24
  services:
    - docker:24-dind
  script:
    - docker login -u "$CI_REGISTRY_USER" -p "$CI_REGISTRY_PASSWORD" $CI_REGISTRY
    - docker build -t $CI_REGISTRY_IMAGE:$CI_COMMIT_SHA .
    - docker push $CI_REGISTRY_IMAGE:$CI_COMMIT_SHA
  only:
    - main
    - develop

deploy:
  stage: deploy
  script:
    - echo "Deploy to production"
  only:
    - main
  when: manual
"""
        else:
            return """stages:
  - test
  - build
  - deploy

test:
  stage: test
  script:
    - echo "Add test commands"

build:
  stage: build
  script:
    - echo "Add build commands"

deploy:
  stage: deploy
  script:
    - echo "Add deployment commands"
  when: manual
"""

    def _generate_env_template(self) -> str:
        a = self.analysis
        
        lines = ["# Environment Variables Template", "# Copy to .env and fill in values", ""]
        
        # Database
        if a.database:
            if a.database == "postgresql":
                lines.extend([
                    "# Database (PostgreSQL)",
                    "DB_HOST=localhost",
                    "DB_PORT=5432",
                    "DB_USER=your_user",
                    "DB_PASSWORD=your_password",
                    "DB_NAME=your_database",
                    "",
                ])
            elif a.database == "mysql":
                lines.extend([
                    "# Database (MySQL)",
                    "DB_HOST=localhost",
                    "DB_PORT=3306",
                    "DB_USER=your_user",
                    "DB_PASSWORD=your_password",
                    "DB_NAME=your_database",
                    "",
                ])
        
        # Redis
        if "redis" in a.services or any("redis" in dep.lower() for dep in a.dependencies):
            lines.extend([
                "# Redis",
                "REDIS_HOST=localhost",
                "REDIS_PORT=6379",
                "REDIS_PASSWORD=",
                "",
            ])
        
        # App
        lines.extend([
            "# Application",
            f"PORT={a.port or 3000}",
            "ENV=production",
            "LOG_LEVEL=info",
            "",
        ])
        
        # JWT/Auth
        lines.extend([
            "# Authentication",
            "JWT_SECRET=your-super-secret-jwt-key-change-in-production",
            "JWT_EXPIRES_IN=7d",
            "",
        ])
        
        # External services
        lines.extend([
            "# External Services (add as needed)",
            "# SENTRY_DSN=",
            "# STRIPE_SECRET_KEY=",
            "# AWS_ACCESS_KEY_ID=",
            "# AWS_SECRET_ACCESS_KEY=",
            "# AWS_REGION=us-east-1",
            "",
        ])

        return "\n".join(lines)

    def _generate_kubernetes(self) -> dict[str, str]:
        a = self.analysis
        port = a.port or 3000
        name = self.project_path.name if self.project_path else "app"
        
        deployment = f"""apiVersion: apps/v1
kind: Deployment
metadata:
  name: {name}
  labels:
    app: {name}
spec:
  replicas: 3
  selector:
    matchLabels:
      app: {name}
  template:
    metadata:
      labels:
        app: {name}
    spec:
      containers:
      - name: {name}
        image: ghcr.io/{name}:latest
        ports:
        - containerPort: {port}
        envFrom:
        - secretRef:
            name: {name}-secrets
        - configMapRef:
            name: {name}-config
        resources:
          requests:
            memory: "256Mi"
            cpu: "250m"
          limits:
            memory: "512Mi"
            cpu: "500m"
        livenessProbe:
          httpGet:
            path: /health
            port: {port}
          initialDelaySeconds: 30
          periodSeconds: 10
        readinessProbe:
          httpGet:
            path: /health
            port: {port}
          initialDelaySeconds: 5
          periodSeconds: 5
---
apiVersion: v1
kind: Service
metadata:
  name: {name}
spec:
  selector:
    app: {name}
  ports:
  - protocol: TCP
    port: 80
    targetPort: {port}
  type: ClusterIP
---
apiVersion: v1
kind: ConfigMap
metadata:
  name: {name}-config
data:
  ENV: "production"
  PORT: "{port}"
  LOG_LEVEL: "info"
---
apiVersion: v1
kind: Secret
metadata:
  name: {name}-secrets
type: Opaque
stringData:
  DB_PASSWORD: "changeme"
  JWT_SECRET: "changeme"
"""

        ingress = f"""apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: {name}
  annotations:
    nginx.ingress.kubernetes.io/rewrite-target: /
    cert-manager.io/cluster-issuer: letsencrypt-prod
spec:
  tls:
  - hosts:
    - {name}.example.com
    secretName: {name}-tls
  rules:
  - host: {name}.example.com
    http:
      paths:
      - path: /
        pathType: Prefix
        backend:
          service:
            name: {name}
            port:
              number: 80
"""

        hpa = f"""apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: {name}
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: {name}
  minReplicas: 3
  maxReplicas: 10
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
"""

        return {
            "deployment.yaml": deployment,
            "ingress.yaml": ingress,
            "hpa.yaml": hpa,
        }

    def _generate_readme(self) -> str:
        a = self.analysis
        name = self.project_path.name if self.project_path else "Project"
        port = a.port or 3000
        
        readme = f"""# {name}

## Quick Start

### With Docker Compose (Recommended)
```bash
# Copy environment template
cp .env.example .env

# Edit .env with your values
# Then start all services
docker-compose up -d
```

### With Kubernetes
```bash
# Apply configs
kubectl apply -f k8s/
```

## Project Details

- **Type**: {a.project_type}
- **Framework**: {a.framework or "Not detected"}
- **Port**: {port}
- **Database**: {a.database or "None detected"}
- **Build Tool**: {a.build_tool or "Not detected"}

## Environment Variables

See `.env.example` for all required variables.

## Development

```bash
# Install dependencies
{"npm install" if a.project_type == "nodejs" else "pip install -r requirements.txt" if a.project_type == "python" else "go mod download" if a.project_type == "go" else "./mvnw install" if a.build_tool == "maven" else "./gradlew build" if a.build_tool == "gradle" else "cargo build" if a.project_type == "rust" else "# Install dependencies"}

# Run tests
{"npm test" if a.project_type == "nodejs" else "pytest" if a.project_type == "python" else "go test ./..." if a.project_type == "go" else "./mvnw test" if a.build_tool == "maven" else "./gradlew test" if a.build_tool == "gradle" else "cargo test" if a.project_type == "rust" else "# Run tests"}

# Start development server
{"npm run dev" if a.project_type == "nodejs" else "uvicorn app.main:app --reload" if a.framework == "fastapi" else "python manage.py runserver" if a.framework == "django" else "go run main.go" if a.project_type == "go" else "./mvnw spring-boot:run" if a.framework == "spring-boot" else "cargo run" if a.project_type == "rust" else "# Start dev server"}
```

## CI/CD

This project includes:
- GitHub Actions workflow (`.github/workflows/ci-cd.yml`)
- GitLab CI configuration (`.gitlab-ci.yml`)

## Deployment

### Docker
```bash
docker build -t {name} .
docker run -p {port}:{port} --env-file .env {name}
```

### Production Checklist
- [ ] Set strong `JWT_SECRET` in production
- [ ] Configure proper database credentials
- [ ] Set up SSL/TLS certificates
- [ ] Configure monitoring and logging
- [ ] Set up backup strategy for database
- [ ] Configure rate limiting
- [ ] Set up health checks

## License

MIT
"""
        return readme

    async def _generate_with_ai(self) -> DevOpsOutput:
        prompt = f"""Analyze this project and generate complete DevOps configuration:

Project Analysis:
- Type: {self.analysis.project_type}
- Framework: {self.analysis.framework}
- Port: {self.analysis.port}
- Database: {self.analysis.database}
- Build Tool: {self.analysis.build_tool}
- Dependencies: {json.dumps(self.analysis.dependencies)}
- Services: {self.analysis.services}
- Env Vars: {self.analysis.env_vars}

Generate:
1. Dockerfile (multi-stage, production-ready)
2. docker-compose.yml (with database, redis, nginx as needed)
3. GitHub Actions CI/CD (lint, test, build, deploy)
4. GitLab CI configuration
5. .env.example template
6. Kubernetes manifests (Deployment, Service, ConfigMap, Secret, Ingress, HPA)
7. README with deployment instructions

Return as JSON with keys: dockerfile, docker_compose, github_actions, gitlab_ci, env_template, kubernetes (object with deployment.yaml, ingress.yaml, hpa.yaml), readme"""

        messages = [
            LLMMessage(role="system", content="You are a DevOps engineer. Generate production-ready configurations. Return only valid JSON."),
            LLMMessage(role="user", content=prompt),
        ]

        try:
            response = await brain.chat(messages=messages, temperature=0.2)
            data = json.loads(response.content)
            
            return DevOpsOutput(
                dockerfile=data.get("dockerfile", self._generate_dockerfile()),
                docker_compose=data.get("docker_compose", self._generate_docker_compose()),
                github_actions=data.get("github_actions", self._generate_github_actions()),
                gitlab_ci=data.get("gitlab_ci", self._generate_gitlab_ci()),
                env_template=data.get("env_template", self._generate_env_template()),
                kubernetes=data.get("kubernetes", self._generate_kubernetes()),
                readme=data.get("readme", self._generate_readme()),
            )
        except Exception:
            return self._generate_templates()

    def save_outputs(self, output_dir: str = ".devops") -> dict[str, str]:
        output = self._generate_templates()
        out_path = Path(output_dir)
        out_path.mkdir(exist_ok=True)
        
        files = {
            "Dockerfile": output.dockerfile,
            "docker-compose.yml": output.docker_compose,
            ".github/workflows/ci-cd.yml": output.github_actions,
            ".gitlab-ci.yml": output.gitlab_ci,
            ".env.example": output.env_template,
            "README.md": output.readme,
        }
        
        for fname, content in files.items():
            fpath = out_path / fname
            fpath.parent.mkdir(parents=True, exist_ok=True)
            fpath.write_text(content)
        
        for fname, content in output.kubernetes.items():
            fpath = out_path / "k8s" / fname
            fpath.parent.mkdir(parents=True, exist_ok=True)
            fpath.write_text(content)
        
        return {str(k): v for k, v in files.items()}