import sys

sys.dont_write_bytecode = True
from src.service import server  # noqa: E402

if __name__ == "__main__":
    server.run(transport="stdio")
