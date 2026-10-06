from pathlib import Path
import pandas as pd


BASE_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = BASE_DIR / "data" / "model_ready"


def load_excel(filename: str, sheet_name=0):
    """
    Load an Excel file from the model_ready data directory.
    """

    file_path = DATA_DIR / filename

    if not file_path.exists():
        raise FileNotFoundError(
            f"Dataset not found: {file_path}"
        )

    return pd.read_excel(
        file_path,
        sheet_name=sheet_name
    )


def load_sales_data():
    return load_excel(
        "Sales_MODEL_READY_FINAL.xlsx"
    )

def load_multi_year_sales():
    """
    Load and combine all yearly model-ready Sales files.

    Expected filenames:
    Sales_MODEL_READY_YYYY.xlsx
    """

    sales_dir = DATA_DIR / "sales"

    files = sorted(
        sales_dir.glob("Sales_MODEL_READY_*.xlsx")
    )

    if not files:
        raise FileNotFoundError(
            f"No yearly Sales files found in: {sales_dir}"
        )

    frames = []

    for file in files:

        df = pd.read_excel(file)

        # Extract year from filename
        year_text = file.stem.split("_")[-1]

        try:
            source_year = int(year_text)
        except ValueError:
            raise ValueError(
                f"Could not determine year from filename: {file.name}"
            )

        # Keep lineage information
        df["Source_Year"] = source_year
        df["Source_File"] = file.name

        # Distinguish synthetic vs actual history
        df["Data_Origin"] = (
            "ACTUAL"
            if source_year == 2025
            else "SYNTHETIC"
        )

        frames.append(df)

    combined = pd.concat(
        frames,
        ignore_index=True
    )

    return combined