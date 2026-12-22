"""Load test: locust -f tests/load_test.py --host http://localhost:8000

Raise RATE_LIMIT_PER_MINUTE on the server first, or most requests are refused with 429.
"""

import random

from locust import HttpUser, between, task

TOPICS = ["machine learning", "photosynthesis", "linear algebra", "quantum physics", "calculus"]


class Learner(HttpUser):
    wait_time = between(0.5, 1.5)
    host = "http://localhost:8000"

    @task(5)
    def search(self):
        # A number makes every query new, so this measures searching and not the response cache.
        query = f"{random.choice(TOPICS)} lesson {random.randint(1, 1_000_000)}"
        self.client.post("/api/v1/resources/search", json={"query": query})

    @task(2)
    def browse(self):
        self.client.get("/api/v1/resources/?limit=10&resource_type=document")

    @task(1)
    def health(self):
        self.client.get("/health")
