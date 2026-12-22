

import os

from bson import ObjectId
from bson.codec_options import CodecOptions, TypeRegistry
from bson.decimal128 import DecimalDecoder, DecimalEncoder
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from pymongo.write_concern import WriteConcern

DATABASE = "claimlens"
COLLECTION = "audits"
ORDER = [("created_at", -1), ("_id", -1)]

# The API uses Decimal. Store real decimal amounts in MongoDB, including nested
# deduction amounts, and decode them to Decimal on the way back to FastAPI.
MONEY_CODEC = CodecOptions(
    tz_aware=True,
    type_registry=TypeRegistry([DecimalEncoder(), DecimalDecoder()]),
)


class AuditStore:
    """One client per Uvicorn worker. Reuse its connection pool between requests."""

    def __init__(self):
        uri = os.getenv("CLAIMLENS_MONGODB_URI") or "mongodb://127.0.0.1:27017/"
        self.client = MongoClient(
            uri, appname="ClaimLens", connect=False,
            serverSelectionTimeoutMS=1800, connectTimeoutMS=1800, timeoutMS=3500,
        )
        self.records = self.client[DATABASE].get_collection(
            COLLECTION, codec_options=MONEY_CODEC, write_concern=WriteConcern(w=1)
        )
        self.indexed = False

    def close(self):
        self.client.close()

    def ping(self):
        self.client.admin.command("ping")
        return {"status": "ok", "database": DATABASE, "collection": COLLECTION}

    def save(self, report):
        # Defer the first network operation until a request needs the database.
        if not self.indexed:
            self.records.create_index(ORDER)
            self.records.create_index([("claim_number", 1), *ORDER])
            self.indexed = True

        # Every run has its own ID. The same claim can be tested under two policies.
        result = self.records.insert_one(dict(report))
        if not result.acknowledged:
            raise PyMongoError("Insert was not acknowledged.")
        return str(result.inserted_id)

    @staticmethod
    def public_record(document):
        # BSON ObjectId cannot be returned directly as JSON.
        document["audit_id"] = str(document.pop("_id"))
        return document

    def recent(self, *, claim_number, status, skip, limit):
        query = {}
        if claim_number is not None:
            query["claim_number"] = claim_number
        if status is not None:
            query["status"] = status
        # The history screen only needs summaries. Fetch quotes in get().
        projection = {"deductions": 0, "evidence": 0, "warning": 0}
        cursor = self.records.find(query, projection).sort(ORDER).skip(skip).limit(limit)
        return [self.public_record(doc) for doc in cursor]

    def get(self, audit_id):
        doc = self.records.find_one({"_id": ObjectId(audit_id)})
        return None if doc is None else self.public_record(doc)
