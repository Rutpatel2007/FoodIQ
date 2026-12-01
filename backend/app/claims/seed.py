"""Load the curated claim sample into an existing database: python -m backend.app.claims.seed"""
from backend.app.claims.store import seed_claims

if __name__ == "__main__":
    print("claims added:", seed_claims())
