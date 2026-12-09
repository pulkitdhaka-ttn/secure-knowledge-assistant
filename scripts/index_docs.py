from app.ingest.index import get_index


def main() -> None:
    count = get_index().build_from_docs()
    print(f"Indexed {count} chunks.")


if __name__ == "__main__":
    main()