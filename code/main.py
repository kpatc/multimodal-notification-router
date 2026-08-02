from __future__ import annotations

from pathlib import Path

from src.main import run_pipeline


def main() -> None:
    base_dir = Path(__file__).resolve().parents[1]
    run_pipeline(base_dir=base_dir)
    print(f"Wrote predictions to {base_dir / 'dataset' / 'output.csv'}")


if __name__ == "__main__":
    main()
