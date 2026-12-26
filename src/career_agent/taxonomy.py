import re

SKILLS = {
    "Python": "python",
    "Java": "java",
    "JavaScript": r"javascript|(?<!\.)js",
    "TypeScript": "typescript",
    "Go": r"golang|Go programming|(?-i:Go)(?=,|$|/)",
    "Rust": "rust",
    "C++": r"c\+\+",
    "SQL": "sql",
    "PostgreSQL": "postgres(?:ql)?",
    "MySQL": "mysql",
    "SQLite": "sqlite",
    "Redis": "redis",
    "React": r"react(?:\.js)?",
    "Node.js": r"node\.?js",
    "FastAPI": "fastapi",
    "Django": "django",
    "Spring Boot": "spring boot",
    "REST": "rest(?:ful)?(?: apis?)?",
    "Git": "git",
    "Docker": "docker",
    "Kubernetes": "kubernetes|k8s",
    "AWS": "aws|amazon web services",
    "Linux": "linux",
    "Pytest": "pytest",
    "Kafka": "kafka",
    "Pandas": "pandas",
    "AI": "ai|artificial intelligence",
    "LLM": "llms?|large language models?",
    "Machine learning": "machine learning",
    "MCP": "mcp|model context protocol",
    "CI/CD": "ci/cd",
    "Microservices": "microservices?",
    "Flask": "flask",
}
GROUPS = {
    "backend": "Express|NestJS|GraphQL|gRPC|Hibernate|Laravel|Spring|Rails|ASP.NET",
    "frontend": "HTML|CSS|Angular|Vue|Svelte|Next.js|Tailwind|Redux|Webpack|Vite",
    "ai": "PyTorch|TensorFlow|Keras|NumPy|scikit-learn|NLP|OpenCV|Transformers|RAG|LangChain",
    "database": "MongoDB|DynamoDB|Cassandra|Elasticsearch|Snowflake|BigQuery|Oracle|MariaDB",
    "cloud": "Azure|GCP|Lambda|EC2|S3|CloudFormation|Cloud Run",
    "programming": "C#|Ruby|PHP|Kotlin|Scala|Swift|Dart|Bash|Perl",
    "devops": "Terraform|Ansible|Jenkins|GitHub Actions|GitLab CI|Prometheus|"
    "Grafana|Helm|Nginx|Airflow|Spark",
}
for group in GROUPS.values():
    for label in group.split("|"):
        SKILLS[label] = re.escape(label)
SKILLS.update(GCP="gcp|google cloud", Vue=r"vue(?:\.js)?", Express=r"express(?:\.js)?")
IMPLIED = {
    "FastAPI": "Python",
    "Django": "Python",
    "React": "JavaScript",
    "Spring Boot": "Java",
    "PostgreSQL": "SQL",
    "PyTorch": "Python",
}
PATTERNS = {
    k: re.compile(r"(?<![\w+])(?:" + v + r")(?![\w+])", re.I) for k, v in SKILLS.items()
}
