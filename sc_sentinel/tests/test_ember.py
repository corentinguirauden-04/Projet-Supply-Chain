import pandas as pd
from sc_sentinel.sources.ember import normalize_ember_csv, make_province_totals


def test_ember_long_format_normalization(tmp_path):
    path = tmp_path / "ember.csv"
    pd.DataFrame({
        "Area": ["Jiangxi", "Jiangxi", "Jiangxi"],
        "Date": ["2024-01", "2024-01", "2024-01"],
        "Electricity source": ["Coal", "Hydro", "Total generation"],
        "Generation (TWh)": [10.0, 2.0, 12.0],
    }).to_csv(path, index=False)
    normalized = normalize_ember_csv(path)
    totals = make_province_totals(normalized)
    assert len(normalized) == 3
    assert len(totals) == 1
    assert totals.iloc[0].generation_twh == 12.0
    assert totals.iloc[0].province == "Jiangxi"


def test_national_energy_is_sum_of_province_totals():
    from sc_sentinel.analysis.correlation import national_energy_for_join
    totals = pd.DataFrame({
        "province": ["Jiangxi", "Henan", "Jiangxi", "Henan"],
        "date": pd.to_datetime(["2024-01-01", "2024-01-01", "2024-02-01", "2024-02-01"]),
        "generation_twh": [10.0, 20.0, 11.0, 21.0],
    })
    result = national_energy_for_join(totals)
    assert result.energy_value.tolist() == [30.0, 32.0]
    assert set(result.region) == {"China"}
