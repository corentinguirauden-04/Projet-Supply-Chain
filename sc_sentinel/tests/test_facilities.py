from pathlib import Path
from sc_sentinel.facilities import load_facilities


def test_facility_inventory_and_usgs_pilots_merge():
    root = Path(__file__).resolve().parents[1]
    facilities = load_facilities(root / "config/user_china_tungsten_facilities.csv",
                                 root / "config/usgs_tungsten_mines_2026.csv")
    user = facilities[facilities.facility_origin == "user_inventory"]
    mines = facilities[facilities.facility_origin != "user_inventory"]
    assert len(user) == 29
    assert len(mines) == 3
    assert set(mines.facility_id) == {"USGS-W-MINE-01", "USGS-W-MINE-02", "USGS-W-MINE-03"}
    assert (user.coordinate_quality == "approximate").all()
