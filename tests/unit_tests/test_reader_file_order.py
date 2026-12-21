"""Hindcast files listed out of time order.

The files of a hindcast are cataloged in the order they are found, which depends on the
file system and the file names, then sorted into time order. Each time step must be read
from the file holding that time, whatever the order the files were found in.
v0.5.3.12 built the time step to file map before sorting the files, so read fields from the
wrong file when the files were not found in time order.
"""
from glob import glob, escape
from os import path

import numpy as np
import pytest
import xarray as xr

from oceantracker.main import OceanTracker
from oceantracker.field_group_manager import get_file_info

from tests.unit_tests.conftest import demo_hindcast_dir

# demo hindcast whose file names are not in time order,
# file "Random_order_<name order>_schsim2D_<time order>.nc"
READER = dict(
    input_dir=path.join(demo_hindcast_dir, "schsim2D"),
    file_mask="Random_order*.nc",
)
RELEASE = dict(
    name="p",
    points=[[1594500, 5483000], [1596000, 5484000]],
    release_interval=3600,
    pulse_size=5,
)


def _time_order(file_list):
    return sorted(file_list, key=lambda fn: int(path.splitext(fn)[0].split("_")[-1]))


FILE_ORDERS = dict(
    as_listed=None,  # sorted by name, which is not time order for this hindcast
    reverse_time=lambda fl: _time_order(fl)[::-1],
)


def _run(monkeypatch, base_settings, run_output_dir, file_order):
    get_file_list = get_file_info._get_file_list

    def ordered_get_file_list(*args, **kwargs):
        return file_order(get_file_list(*args, **kwargs))

    with monkeypatch.context() as m:
        if file_order is not None:
            m.setattr(get_file_info, "_get_file_list", ordered_get_file_list)

        ot = OceanTracker()
        ot.settings(**{**base_settings,
                       "run_output_dir": run_output_dir,
                       "write_tracks": True,
                       })
        ot.add_class("reader", **READER)
        ot.add_class("release_groups", **RELEASE)
        case_info_file = ot.run()
    assert case_info_file is not None, f"run failed, see {run_output_dir}"

    track_files = glob(path.join(escape(run_output_dir), "tracks*.nc"))
    assert len(track_files) == 1, f"expected one tracks file in {run_output_dir}, found {track_files}"
    with xr.open_dataset(track_files[0], decode_timedelta=False) as ds:
        return {name: ds[name].values for name in ds.data_vars}


@pytest.mark.parametrize("file_order", FILE_ORDERS)
def test_tracks_independent_of_file_listing_order(monkeypatch, base_settings, default_run_output_dir, file_order):
    # files listed in time order is the reference
    expected = _run(monkeypatch, base_settings, path.join(default_run_output_dir, "time_order"), _time_order)
    tracks = _run(monkeypatch, base_settings, path.join(default_run_output_dir, file_order), FILE_ORDERS[file_order])

    assert tracks.keys() == expected.keys()
    for name in expected:
        np.testing.assert_array_equal(tracks[name], expected[name], err_msg=f'track variable "{name}"')

