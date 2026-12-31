#!/usr/bin/env python3
"""C4 container diagram example for generate_diagram.py.

Run: python3 c4_example.py [outdir]   (writes c4-container-example.svg/.excalidraw)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import generate_diagram as g  # noqa: E402

g.OUT = sys.argv[1] if len(sys.argv) > 1 else "."
g.emit(
    "c4-container-example", 1000, 700,
    title="Container diagram: online bookstore",
    subtitle="the containers inside the bookstore and how they talk",
    boundaries=[{"x": 220, "y": 230, "w": 760, "h": 300, "kind": "system",
                 "name": "Online bookstore"}],
    c4=[
        {"id": "buyer", "kind": "person", "x": 250, "y": 70, "w": 200, "h": 115,
         "name": "Buyer", "desc": "Browses and orders books"},
        {"id": "web", "kind": "container", "x": 250, "y": 280, "w": 200, "h": 100,
         "name": "Storefront API", "tech": "FastAPI", "desc": "Catalog search and checkout"},
        {"id": "db", "kind": "container_db", "x": 250, "y": 420, "w": 200, "h": 95,
         "name": "Orders DB", "tech": "PostgreSQL", "desc": "Orders and stock"},
        {"id": "bus", "kind": "container_queue", "x": 530, "y": 295, "w": 170, "h": 70,
         "name": "order.placed", "tech": "Kafka topic"},
        {"id": "notify", "kind": "container", "x": 760, "y": 280, "w": 200, "h": 100,
         "name": "Notifier", "tech": "Python, aiokafka", "desc": "Emails the buyer"},
        {"id": "mail", "kind": "system_ext", "x": 760, "y": 590, "w": 200, "h": 80,
         "name": "Mail provider", "desc": "Delivers email"},
    ],
    rels=[
        {"src": "buyer", "dst": "web", "label": "Places orders", "tech": "HTTPS/JSON", "lx": 50},
        {"src": "web", "dst": "db", "label": "Reads and writes", "tech": "SQL", "lx": 55},
        {"src": "web", "dst": "bus", "label": "Publishes", "tech": "Avro", "dashed": True, "ly": -24},
        {"src": "bus", "dst": "notify", "label": "Consumes", "dashed": True, "ly": -16},
        {"src": "notify", "dst": "mail", "label": "Sends email", "tech": "SMTP", "lx": 50},
    ],
    key={"x": 30, "y": 560, "cols": 2, "colw": 190, "dashed": "asynchronous (events)"},
)
