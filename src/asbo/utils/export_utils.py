"""CSV / data export helpers for ASBO. Pure (no Streamlit or DB dependencies).

Mirrors the ``df.to_csv(...).encode("utf-8-sig")`` pattern used by the export
and activity-log pages. Available for incremental adoption.
"""
import pandas as pd


def dataframe_to_csv_bytes(dataframe: pd.DataFrame, index: bool = False) -> bytes:
    """Encode a DataFrame as UTF-8 (BOM) CSV bytes suitable for st.download_button.

    The BOM (``utf-8-sig``) ensures Hangul renders correctly when the file is
    opened in Excel.
    """
    return dataframe.to_csv(index=index).encode("utf-8-sig")
