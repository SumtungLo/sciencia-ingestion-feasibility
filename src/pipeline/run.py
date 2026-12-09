"""Step 4 entry point: collect -> process -> store, in one command."""
import sys
from .collect import collect
from .ingest import connect, ingest_file

if __name__ == "__main__":
    path = collect(int(sys.argv[1])) if len(sys.argv) > 1 else collect()
    print(ingest_file(connect(), path))
